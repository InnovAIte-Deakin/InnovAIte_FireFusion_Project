# FireFusion MediaEval multimodal dataset

This dataset pairs 13,670 social-media posts with 381 images for evaluating whether a post uses an image misleadingly. The label applies to the post and its images together. For example, a genuine photograph of an earlier storm can receive the `fake` label when the post presents it as a current event.

## Dataset splits

| Records | Posts | Real (0) | Fake (1) | Distinct images |
| --- | ---: | ---: | ---: | ---: |
| [Training](mediaeval/train.jsonl) | 10,185 | 4,003 | 6,182 | 263 |
| [Validation](mediaeval/validation.jsonl) | 1,553 | 987 | 566 | 70 |
| [Test](mediaeval/test.jsonl) | 1,932 | 1,215 | 717 | 48 |

Use the same split for text-only, image-only and combined models. Posts that share an image, the same non-empty normalised text, or a confirmed variant of a photograph stay together. The test split preserves the published test assignment for the included still-image posts.

## Read a post

Each line in a split file is a UTF-8 JSON object. Keep `post_id` and `group_id` as strings. Use `text` and the pixels referenced by `image_paths` as inputs. Use `label` as the target and `media_use_label` for its readable name.

Run this example from the repository root. Image paths resolve relative to the `mediaeval` folder.

```python
import json
from pathlib import Path
from PIL import Image

dataset = Path("ai-modelling/src/data/misinformation/multi-modal/mediaeval")
with (dataset / "train.jsonl").open(encoding="utf-8") as records:
    post = json.loads(next(records))

print(post["text"], post["media_use_label"])
for path in post["image_paths"]:
    with Image.open(dataset / path) as image:
        print(image.size, image.mode)
```

- The [images](mediaeval/images/) are full-resolution RGB PNGs. Apply the resize and normalisation settings required by your image encoder when loading them. The [image index](mediaeval/image_sources.jsonl) records image dimensions and provenance for auditing.
- The 140 posts with multiple images retain their ordered image lists. Score each post once. One training post has an empty text field after URL removal and still has an image and a label.
- The benchmark covers international news events. Its scores describe performance on those events. Australian bushfire claim verification needs its own evaluation set.

## Verify or export

The [Python script](prepare_mediaeval.py) works with Python 3.10+ and Pillow. With your Python environment active, run this command from the repository root to check all records, image references, pixel hashes, labels and split boundaries.

```powershell
python ai-modelling/src/data/misinformation/multi-modal/prepare_mediaeval.py
```

To create a verified copy with the same relative image paths, supply a destination directory.

```powershell
python ai-modelling/src/data/misinformation/multi-modal/prepare_mediaeval.py --output ./mediaeval-export
```

## Attribution

The dataset is based on the MediaEval 2015 *Verifying Multimedia Use* benchmark. The requested research citation is Boididou et al. (2018), *Detection and visualization of misleading content on Twitter*, International Journal of Multimedia Information Retrieval, 7, 71–86. [Benchmark task](https://www.multimediaeval.org/mediaeval2015/verifyingmultimediause/) · [Research paper](https://doi.org/10.1007/s13735-017-0143-x)
