"""`python -m app.ai.prefetch`: download the local models into the data volume, with resume and retries:
the sentence-transformers embedder/reranker of the active profile (HF_HOME) and Docling's layout and
table-structure models (DOCLING_ARTIFACTS_PATH; OCR models are never fetched). Run once after setup;
workers then start without network access. API-served models need nothing here."""

import sys
import time

from huggingface_hub import snapshot_download

from app.ai.registry import get_registry

PATTERNS = ["*.json", "*.safetensors", "*.model", "*.txt", "*.py", "1_Pooling/*", "*.md"]


def local_models() -> list[str]:
    reg = get_registry()
    out = []
    for p in ("embed", "rerank"):
        m = reg.resolve(p)
        if m.provider_kind == "sentence_transformers":
            out.append(str(m.entry["model"]))
    return out


def docling_models() -> bool:
    from pathlib import Path

    from docling.utils.model_downloader import download_models

    from app.settings import get_settings

    target = Path(get_settings().docling_artifacts_path)
    print(f"Downloading Docling layout + table models to {target}…", flush=True)
    flags = {k: False for k in ("with_tableformer_v2", "with_code_formula", "with_picture_classifier", "with_smolvlm",
                                "with_granitedocling", "with_granitedocling_mlx", "with_smoldocling",
                                "with_smoldocling_mlx", "with_granite_vision", "with_rapidocr", "with_easyocr")}
    for attempt in range(1, 6):
        try:
            download_models(output_dir=target, progress=False, with_layout=True, with_tableformer=True, **flags)
            print("  ready", flush=True)
            return True
        except Exception as exc:
            print(f"  failed (attempt {attempt}): {type(exc).__name__}: {str(exc)[:200]}", flush=True)
            time.sleep(5 * attempt)
    return False


def main() -> int:
    docling_ok = docling_models()
    models = local_models()
    if not models:
        print("No local models in the active profile; nothing to download.")
        return 0
    failed = []
    for model in models:
        for attempt in range(1, 6):
            try:
                print(f"Downloading {model} (attempt {attempt})…", flush=True)
                path = snapshot_download(model, allow_patterns=PATTERNS)
                print(f"  ready: {path}", flush=True)
                break
            except Exception as exc:  # resume on the next attempt
                print(f"  failed: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
                time.sleep(5 * attempt)
        else:
            failed.append(model)
    if not docling_ok:
        failed.append("Docling models")
    if failed:
        print(f"Could not download: {', '.join(failed)}. If downloads stall, set HF_HUB_DISABLE_XET=1 in .env.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
