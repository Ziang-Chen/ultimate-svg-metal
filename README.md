# Unlimited-SVG for Apple Silicon

Drop in an image, watch the SVG take shape, then save the vector or export the drawing as a GIF. The model runs locally on Apple MLX and Metal.

**[Download for Mac](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)** · [Run it](#run-on-your-mac) · [Compare the weights](#model-and-performance) · [Use the CLI](#command-line)

![Strawberry hamster beside the SVG generated on an Apple M5](docs/images/strawberry-hamster-workbench.jpg)

## Run on your Mac

1. Download and unzip the project on an Apple Silicon Mac. Double-click **Run.command** in Finder, or run `bash Run.command` in Terminal.
2. On first launch, choose which weights to download. **BF16** downloads Baidu’s original weights and supporting files (6.68 GB total). **Q8** downloads the community 8-bit MLX version (3.57 GB total). Choose **All versions** to install both. Downloads resume when you run the launcher again. Leave room for the environment and temporary download files as well.
3. Keep the terminal open and visit **[127.0.0.1:7861](http://127.0.0.1:7861/)**. Drop in an image and click **Generate SVG**. Use **Download SVG** to save the result at the original image dimensions.

To add another version later, run `bash Run.command install q8` or `bash Run.command install bf16`. In the workbench, use the weight selector beside **MLX · Metal**. Finish or cancel active and queued jobs first. Switching keeps the page open, releases the current model process, then loads the selected weights. Press **Ctrl-C** in the service terminal to release the model when you're done. Once the environment and weights are installed, inference works offline.

## See the result

The cover is a saved BF16 run on a 16 GB Apple M5. Greedy decoding missed the hamster’s pink cheeks. Setting **Temperature** to **0.25** kept both cheeks, the leaf bow and the strawberry seeds. That run produced 3,431 tokens at 78.04 tok/s and took 66.8 seconds including image processing. [Original PNG](examples/strawberry-hamster.png) · [Generated SVG](examples/strawberry-hamster.svg) · [Pixel difference ×4](docs/images/strawberry-hamster-difference.png).

![Six-second drawing replay with the source image, SVG rendering and synchronized SVG markup](docs/images/strawberry-hamster-replay.gif)

To make this replay, choose **Strawberry hamster** in **Example**, click **Export GIF**, then set **6 seconds**, **960 px** and **10 fps**. The replay follows the drawing order in the finished SVG. The MP4 is a copy of the exported GIF for video players. [Download GIF](docs/images/strawberry-hamster-replay.gif) · [Download MP4](docs/images/strawberry-hamster-replay.mp4).

While a new image is generating, switch between **Preview** and **Source** to see the paths arrive. **Queue** lets you cancel a waiting or active job. Expand **Performance dashboards** to see CPU and GPU utilization, GPU use of unified memory, and the token rate over time.

## Model and performance

I ran each input three times per weight version on an Apple M5 with 16 GB of unified memory. The model was already loaded. I alternated the two PNGs and used greedy decoding for every run. Click a weight name to inspect its output. The table shows medians. Parentheses give the slowest and fastest decode rates observed. Decode speed measures the interval between the first and last output tokens. Time to first token and total time include image processing and prompt prefill. Total time excludes model startup and queue time.

| Input | Weights | Output tokens | Decode tok/s (range) | First token | Total time |
| --- | --- | ---: | ---: | ---: | ---: |
| [Validation accuracy chart](examples/validation-accuracy.png) | [BF16](examples/validation-accuracy.svg) | 983 | 77.4 (43.0–80.7) | 19.3 s | 32.0 s |
| [Validation accuracy chart](examples/validation-accuracy.png) | [Q8](examples/variants/validation-accuracy-q8.svg) | 916 | 144.2 (126.3–148.6) | 2.5 s | 8.8 s |
| [Frog in a mug](examples/frog-mug.png) | [BF16](examples/frog-mug.svg) | 1,446 | 68.4 (21.7–77.4) | 23.7 s | 48.3 s |
| [Frog in a mug](examples/frog-mug.png) | [Q8](examples/variants/frog-mug-q8.svg) | 1,881 | 133.3 (127.9–141.5) | 2.8 s | 16.9 s |

The model has 3.34B parameters, about 0.5B active per decoding step. The [original BF16 checkpoint](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c) and the [8-bit MLX checkpoint](https://huggingface.co/anionex/Unlimited-SVG-MLX-Q8/tree/2825b70df2c378b2cf2339568e9ed8731ccfa820) share the same source weights. In the default greedy path, the MLX engine uses a candidate shortlist for the output projection. Set `SVG_SCREENED_HEAD=0` when starting the service to use the full vocabulary projection. [BF16 hashes](bf16.sha256) · [Q8 hashes](q8.sha256) · [Pinned dependencies](uv.lock).

On two earlier BF16 comparisons, enabling the shortlist raised decode speed from 78.04 to 101.58 tok/s on a 521-token badge and from 74.95 to 105.19 tok/s on a 154-token icon. Both settings produced byte-identical SVGs for each of those inputs.

<details>
<summary>Earlier BF16 runs on three stickers</summary>

Each link opens the SVG produced by that run.

| Input | Greedy with repetition penalty 1.05 | Sampling at temperature 0.7 and top-p 0.9 |
| --- | ---: | ---: |
| Scarf penguin | [91.05 tok/s](examples/variants/scarf-penguin-penalty.svg) | [87.50 tok/s](examples/variants/scarf-penguin-sampling.svg) |
| Frog in a mug | [92.89 tok/s](examples/variants/frog-mug-penalty.svg) | [90.28 tok/s](examples/variants/frog-mug-sampling.svg) |
| Toy rocket | [91.82 tok/s](examples/variants/toy-rocket-penalty.svg) | [88.59 tok/s](examples/variants/toy-rocket-sampling.svg) |

</details>

### When a drawing looks incomplete

| Input | What happened on BF16 |
| --- | --- |
| [Teacup red panda PNG](examples/teacup-panda.png) · [SVG](examples/teacup-panda.svg) | Greedy decoding repeated coordinates until the 30,000-token limit. With temperature 0.5, top-p 0.92, top-k 50 and repetition penalty 1, one run finished in 9,399 tokens. It kept the expression, paws and cup handle, and simplified the flower on the cup. |
| [Accuracy chart PNG](examples/validation-accuracy.png) · [SVG](examples/validation-accuracy.svg) | Greedy decoding kept both series, all eight point locations and the tick labels. It changed the orange square markers to circles and clipped the vertical axis title. Temperatures 0.2 and 0.5 also missed the marker shape. |

## Command line

Run these from the project folder. Choose the commands you need.

```sh
bash Run.command install bf16 q8                    # download and verify both versions
bash Run.command models                              # list installed and active weights
bash Run.command serve --weights bf16                # start the local service
```

When installing more than one version, list your preferred startup weight first. With the service running, open a second terminal in the same folder.

```sh
bash Run.command switch q8
bash Run.command convert examples/validation-accuracy.png chart-q8.svg --weights q8
```

The CLI prints output tokens, decode speed and conversion time. It reuses the running model. With the service stopped, `convert` starts a temporary model worker and releases it when the SVG is saved. Omit the output path to save beside the input. You can also use `bash Run.command examples/scarf-penguin.png penguin.svg`.

The browser handles previews and GIF export. The local HTTP service owns the FIFO queue and weight switches. The CLI manages installation and sends conversions to the same service. Only the model worker loads the weights onto Metal.

## Credits and license

The model is [Baidu Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c). The Mac runtime uses [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) and [Apple MLX](https://github.com/ml-explore/mlx). The streaming preview and GIF exporter are adapted from the [upstream demo](https://unlimited-svg.github.io/demo/). See the [MIT license](LICENSE) and [third-party notices](assets/NOTICE.md).
