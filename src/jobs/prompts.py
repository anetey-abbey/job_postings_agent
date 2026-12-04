from pathlib import Path

FOLDER = Path(__file__).with_name("prompts")


def latest(name: str) -> Path:
    """Return the file with the highest version of a prompt, such as extract-v3.txt."""
    files = FOLDER.glob(f"{name}-v*.txt")
    return max(files, key=lambda file: int(file.stem.rsplit("-v", 1)[1]))


def load(name: str) -> str:
    """Read the latest version of a prompt."""
    return latest(name).read_text().strip()


def version(name: str) -> str:
    """Return the latest version of a prompt, such as v3."""
    return latest(name).stem.rsplit("-", 1)[1]
