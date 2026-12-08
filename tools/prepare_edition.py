"""Prepare the local source document, cover and pinned Bootstrap stylesheet."""
import argparse
import json
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path


DOCS = Path(__file__).resolve().parents[1] / "docs"
ASSETS = DOCS / "assets" / "2026"


def prepare(source):
    ASSETS.mkdir(parents=True, exist_ok=True)
    destination = ASSETS / "programme-technique.pdf"
    if source.resolve() != destination.resolve():
        shutil.copyfile(source, destination)
    subprocess.run(["pdftocairo", "-f", "1", "-l", "1", "-singlefile", "-scale-to", "680",
                    "-jpeg", str(source), str(ASSETS / "couverture")], check=True)
    lock = json.loads((DOCS / "package-lock.json").read_text())
    pin = lock["packages"]["node_modules/bootstrap"]
    with tempfile.TemporaryDirectory() as temp:
        result = subprocess.run(["npm", "pack", pin["resolved"], "--json", "--ignore-scripts"],
                                check=True, cwd=temp, capture_output=True, text=True)
        package, = json.loads(result.stdout)
        if package["integrity"] != pin["integrity"]:
            raise ValueError("La distribution Bootstrap ne correspond pas au fichier de verrouillage.")
        with tarfile.open(Path(temp) / package["filename"]) as archive:
            for name in ("dist/css/bootstrap.min.css", "dist/css/bootstrap.min.css.map", "LICENSE"):
                asset = archive.extractfile("package/" + name)
                if asset is None:
                    raise ValueError(f"Fichier Bootstrap absent : {name}")
                (ASSETS / Path(name).name.replace("LICENSE", "bootstrap-LICENSE.txt")).write_bytes(asset.read())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    prepare(parser.parse_args().pdf.resolve(strict=True))
