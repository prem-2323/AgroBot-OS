"""Prepare reproducible non-maize examples in a separate build cache."""
import argparse
import csv
import random
import shutil
import tarfile
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path


def archive(cache, name, url):
    dest = cache / name
    if not dest.exists():
        partial = dest.with_suffix(".partial")
        urllib.request.urlretrieve(url, partial)
        partial.replace(dest)
    return dest


def prepare(cache):
    cache.mkdir(exist_ok=True, parents=True)
    records = []

    def save(stream, split, source, name):
        path = Path("images") / split / source / name
        dest = cache / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("wb") as output:
            shutil.copyfileobj(stream, output)
        records.append((split, source, path.as_posix()))

    for original, split in [("train", "train"), ("validation", "val"), ("test", "test")]:
        name = original + ".zip"
        url = "https://huggingface.co/datasets/AI-Lab-Makerere/beans/resolve/main/data/" + name
        with zipfile.ZipFile(archive(cache, name, url)) as z:
            for member in sorted(z.namelist()):
                if member.lower().endswith((".jpg", ".jpeg", ".png")):
                    with z.open(member) as stream:
                        save(stream, split, "bean_leaf", member.replace("/", "_"))

    url = "https://s3.amazonaws.com/fast-ai-imageclas/imagenette2-160.tgz"
    with tarfile.open(archive(cache, "imagenette.tgz", url)) as tar:
        classes = defaultdict(list)
        for item in tar:
            parts = Path(item.name).parts
            if len(parts) == 4 and parts[1] in {"train", "val"} and item.name.lower().endswith(".jpeg"):
                classes[(parts[1], parts[2])].append(item.name)
        selected = {}
        for (part, label), names in sorted(classes.items()):
            names.sort()
            random.Random(f"maize-pi-{part}-{label}").shuffle(names)
            if part == "train":
                selected.update((name, "train") for name in names[:160])
            else:
                selected.update((name, "val") for name in names[:40])
                selected.update((name, "test") for name in names[40:80])
    # Sequential decompression avoids thousands of seeks into the gzip stream.
    with tarfile.open(cache / "imagenette.tgz", "r|gz") as tar:
        for item in tar:
            if item.name in selected:
                with tar.extractfile(item) as stream:
                    save(stream, selected[item.name], "everyday", Path(item.name).name)
    with (cache / "negatives.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["split", "source", "path"])
        writer.writerows(records)
    print(f"Prepared {len(records)} negative examples.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    prepare(parser.parse_args().cache)
