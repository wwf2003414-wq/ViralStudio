"""Restore the workbench's model files from its private GitHub release."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
REPO = "wwf2003414-wq/ViralStudio"
TAG = "models-v1"
FILES = {
    "speech/model.int8.onnx": "12ca1a2ae7ecf3e0019ef2822307ee0b5cadc9196569e379b4c4026f8205276d",
    "yamnet.onnx": "844ee869ca5426d12c6aa1876280c40099487bda74827da1ccbeeaffbe7143dd",
    "objects.onnx": "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def restore():
    for name, expected in FILES.items():
        target = ROOT / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as folder:
                subprocess.run(["gh", "release", "download", TAG, "--repo", REPO,
                                "--pattern", target.name, "--dir", folder], check=True)
                data = Path(folder) / target.name
                if digest(data) != expected:
                    raise SystemExit(f"Checksum mismatch on download: {name}")
                if not target.exists():
                    data.rename(target)
        if digest(target) != expected:
            raise SystemExit(f"Unexpected local file, left untouched: {name}")
        print(f"Verified  {name}")


if __name__ == "__main__":
    restore()
