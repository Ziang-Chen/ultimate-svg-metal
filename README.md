# Unlimited-SVG for Apple Silicon

Turn a bitmap into an editable SVG on your Mac. The web workbench streams the drawing as Baidu’s Unlimited-SVG model runs locally on Apple MLX and Metal.

**[Download for Mac](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)** · Unzip, double-click **Run.command**, then open the [local workbench](http://127.0.0.1:7861/).

![Strawberry hamster input and generated SVG shown side by side in the local workbench](docs/images/strawberry-hamster-workbench.jpg)

The **Strawberry hamster** example produced **3,431 tokens at 78.04 tok/s** on a 16 GB Apple M5, using temperature 0.25, top-p 1, top-k 0. The conversion took **66.8 seconds** including image processing. Greedy decoding omitted the pink cheeks. This sampled run kept both cheeks, the leaf bow and the strawberry seeds. [Original PNG](examples/strawberry-hamster.png) · [Generated SVG](examples/strawberry-hamster.svg) · [Pixel difference ×4](docs/images/strawberry-hamster-difference.png).

## Run on your Mac

1. Download and unzip the project on an Apple Silicon Mac. Double-click **Run.command** in Finder. You can also run `bash Run.command` from the extracted folder.
2. The first launch installs the pinned Python environment and downloads the **6.67 GB BF16 checkpoint**. Allow 16 GB of free disk space for setup. If the download stops, run the launcher again to resume.
3. Keep the terminal open, visit **[127.0.0.1:7861](http://127.0.0.1:7861/)**, drop in an image, and click **Generate SVG**. When it finishes, choose **Download SVG**.

After setup you can work offline. Press **Ctrl-C** in the launcher terminal to stop the service.

## Inside the workbench

- Choose an image from the **Example** menu to view its saved output, or click **Generate SVG** to run the model again.
- Switch between the **Original** image and the padded **Model input**. Click either image to fit it to the viewer or inspect it at 100%.
- Watch the **Preview** or read the streamed **Source**. While the model defines reusable colors and shapes, the preview shows gradient swatches and individual components. It switches to the drawing when the model places shapes on the canvas. Copy the SVG, download it at the original image dimensions, or export a GIF of the drawing process.
- Use **Queue** to cancel a waiting or active job. Expand **Performance dashboards** to see the **System** and **Generation** panels. They sample device-wide GPU memory, CPU and GPU utilization, decoding speed, and token count once per second.

## Command line

```sh
bash Run.command examples/scarf-penguin.png penguin.svg
```

The CLI reuses the running model when available. Omit the output path to save the SVG beside the input image.

## Model and performance

These are individual runs on an Apple M5 with 16 GB of unified memory, using the default greedy decoder and the original BF16 weights. The example picker loads each saved pair and its measured rate.

| Example | Input PNG | Generated SVG | Output tokens | Avg. decode speed |
| --- | :---: | :---: | ---: | ---: |
| Scarf penguin | [<img src="examples/scarf-penguin.png" width="90" alt="Scarf penguin input">](examples/scarf-penguin.png) | [<img src="examples/scarf-penguin.svg" width="90" alt="Scarf penguin SVG">](examples/scarf-penguin.svg) | 2,854 | **107.26 tok/s** |
| Frog in a mug | [<img src="examples/frog-mug.png" width="90" alt="Frog in a mug input">](examples/frog-mug.png) | [<img src="examples/frog-mug.svg" width="90" alt="Frog in a mug SVG">](examples/frog-mug.svg) | 1,446 | **109.09 tok/s** |
| Toy rocket | [<img src="examples/toy-rocket.png" width="90" alt="Toy rocket input">](examples/toy-rocket.png) | [<img src="examples/toy-rocket.svg" width="90" alt="Toy rocket SVG">](examples/toy-rocket.svg) | 1,976 | **110.53 tok/s** |
| Tangerine cat | [<img src="assets/tangerine-cat.png" width="90" alt="Tangerine cat input">](assets/tangerine-cat.png) | [<img src="assets/tangerine-cat.svg" width="90" alt="Tangerine cat SVG">](assets/tangerine-cat.svg) | 1,573 | **67.0 tok/s** |

Decode speed is the number of token intervals divided by the time between the first and last output tokens. Image encoding and prompt prefill contribute to the total conversion time.

On a separate **same-image comparison**, enabling the candidate shortlist raised greedy decoding from 78.04 to 101.58 tok/s on a 521-token badge and from 74.95 to 105.19 tok/s on a 154-token icon. The SVG bytes matched across both modes for each input. The sticker rows above use different images and do not measure a before-and-after speedup.

<details>
<summary>Additional decoding settings on the same sticker inputs</summary>

Each link opens the SVG produced by that run.

| Input | Greedy with repetition penalty 1.05 | Sampling at temperature 0.7 and top-p 0.9 |
| --- | ---: | ---: |
| Scarf penguin | [91.05 tok/s](examples/variants/scarf-penguin-penalty.svg) | [87.50 tok/s](examples/variants/scarf-penguin-sampling.svg) |
| Frog in a mug | [92.89 tok/s](examples/variants/frog-mug-penalty.svg) | [90.28 tok/s](examples/variants/frog-mug-sampling.svg) |
| Toy rocket | [91.82 tok/s](examples/variants/toy-rocket-penalty.svg) | [88.59 tok/s](examples/variants/toy-rocket-sampling.svg) |

</details>

The checkpoint contains 3.34B parameters, with about 0.5B active per decoding step. The default decoder shortlists candidates with a Q4 index and scores them with the original BF16 weights. For full vocabulary projection, restart with `SVG_SCREENED_HEAD=0 bash Run.command`. [Checkpoint hashes](bf16.sha256) · [Pinned dependencies](uv.lock).

### When a drawing looks incomplete

Open **Decoding settings** to rerun the same input with different settings. These saved runs illustrate how the result depends on the image.

| Input | Settings and result |
| --- | --- |
| [Teacup red panda PNG](examples/teacup-panda.png) · [SVG](examples/teacup-panda.svg) | Greedy decoding repeated coordinates until the 30,000-token limit. With temperature 0.5, top-p 0.92, top-k 50 and repetition penalty 1, one run finished in 9,399 tokens. It preserved the expression, paws and cup handle, and simplified the flower on the cup. |
| [Illustrative accuracy chart PNG](examples/validation-accuracy.png) · [SVG](examples/validation-accuracy.svg) | Greedy decoding preserved both series, all eight point locations and the tick labels. It turned the orange square markers into circles and clipped the vertical axis title. Sampling at temperatures 0.2 and 0.5 also missed the marker shape. |

## Credits and license

The model is [Baidu Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c). The Mac runtime uses [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) and [Apple MLX](https://github.com/ml-explore/mlx). The streaming preview and GIF exporter are adapted from the [upstream demo](https://unlimited-svg.github.io/demo/). See the [MIT license](LICENSE) and [third-party notices](assets/NOTICE.md).
