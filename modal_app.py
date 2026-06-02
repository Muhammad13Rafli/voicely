"""
Voicely — Modal GPU inference pipeline
Whisper transcription + LLM summarization on A100 40GB
"""
import modal

app = modal.App("voicely")

# Image with dependencies
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "torch==2.4.0",
        "transformers==4.46.0",
        "accelerate==1.1.0",
        "faster-whisper>=1.1.0",
        "soundfile>=0.12.0",
        "numpy<2",
        "huggingface_hub>=0.26.0",
        extra_index_url="https://download.pytorch.org/whl/cu121",
    )
)

vol = modal.Volume.from_name("voicely-models", create_if_missing=True)
MODEL_DIR = "/root/models"


@app.cls(image=image, gpu="A100", volumes={MODEL_DIR: vol}, timeout=600, scaledown_window=120)
class VoicelyInference:
    """GPU inference class — loads models once, serves multiple requests."""

    @modal.enter()
    def load_models(self):
        import torch
        from faster_whisper import WhisperModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.device = "cuda"

        # Whisper large-v3 via faster-whisper (CTranslate2 — fast, low VRAM)
        print("Loading Whisper large-v3...")
        self.whisper_model = WhisperModel(
            "large-v3",
            device="cuda",
            compute_type="float16",
            download_root=MODEL_DIR,
        )
        print("Whisper loaded.")

        # Qwen2.5-7B-Instruct for summarization
        print("Loading Qwen2.5-7B-Instruct...")
        llm_id = "Qwen/Qwen2.5-7B-Instruct"
        self.llm_tokenizer = AutoTokenizer.from_pretrained(llm_id, cache_dir=MODEL_DIR)
        self.llm_model = AutoModelForCausalLM.from_pretrained(
            llm_id, torch_dtype=torch.float16, device_map="auto", cache_dir=MODEL_DIR
        )
        print("LLM loaded. Pipeline ready.")

    @modal.method()
    def transcribe(self, audio_bytes: bytes, language: str = None) -> dict:
        """Transcribe audio bytes to text."""
        import time
        import tempfile
        import os

        t0 = time.time()

        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f:
            f.write(audio_bytes)
            tmp_path = f.name

        try:
            segments, info = self.whisper_model.transcribe(
                tmp_path, language=language, beam_size=5, vad_filter=True
            )
            text = " ".join(seg.text for seg in segments).strip()
            duration = info.duration
        finally:
            os.unlink(tmp_path)

        elapsed = time.time() - t0
        return {
            "text": text,
            "duration_sec": round(duration, 1),
            "process_time": round(elapsed, 2),
            "speed_ratio": round(duration / elapsed, 1) if elapsed > 0 else 0,
            "language": info.language,
        }

    @modal.method()
    def summarize(self, text: str, lang: str = "id") -> dict:
        """Summarize text using LLM."""
        import time
        import torch

        t0 = time.time()

        lang_map = {
            "id": "Ringkas dalam Bahasa Indonesia. Gunakan bullet points.",
            "en": "Summarize in English. Use bullet points.",
            "auto": "Summarize in the same language as the input text. Use bullet points.",
        }
        lang_instruction = lang_map.get(lang, lang_map["auto"])

        messages = [
            {
                "role": "system",
                "content": (
                    "Kamu adalah asisten yang ahli meringkas rekaman audio. "
                    "Buat: 1) Ringkasan singkat (3-5 poin), 2) Action items (jika ada), "
                    "3) Key points penting. Format yang rapi dan mudah dibaca."
                ),
            },
            {
                "role": "user",
                "content": f"{lang_instruction}\n\nTeks dari rekaman audio:\n\n{text[:6000]}",
            },
        ]

        prompt = self.llm_tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.llm_tokenizer(prompt, return_tensors="pt").to(self.llm_model.device)

        with torch.no_grad():
            outputs = self.llm_model.generate(
                **inputs, max_new_tokens=1024, temperature=0.3, top_p=0.9, do_sample=True
            )

        generated = outputs[0][inputs["input_ids"].shape[-1]:]
        summary = self.llm_tokenizer.decode(generated, skip_special_tokens=True).strip()

        return {"summary": summary, "process_time": round(time.time() - t0, 2)}

    @modal.method()
    def process_audio(self, audio_bytes: bytes, language: str = None, lang: str = "id") -> dict:
        """Full pipeline: audio → transcript + summary."""
        transcript = self.transcribe.local(audio_bytes, language)
        summary = self.summarize.local(transcript["text"], lang)

        return {
            "transcript": transcript["text"],
            "summary": summary["summary"],
            "duration_sec": transcript["duration_sec"],
            "transcribe_time": transcript["process_time"],
            "summarize_time": summary["process_time"],
            "total_time": round(transcript["process_time"] + summary["process_time"], 2),
            "speed_ratio": transcript["speed_ratio"],
            "detected_language": transcript.get("language", "unknown"),
        }
