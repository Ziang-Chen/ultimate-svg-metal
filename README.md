# Unlimited-SVG for Apple Silicon

Turn a bitmap into an editable SVG on your Mac. The web workbench streams the drawing as Baidu’s Unlimited-SVG model runs locally on Apple MLX and Metal.

**[Download for Mac](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)** · Unzip, double-click **Run.command**, then open the [local workbench](http://127.0.0.1:7861/).

![The original DataDecide research figure on the left and the SVG generated on an Apple M5 on the right](docs/images/figure-comparison.webp)

Figure 1 from [DataDecide (Magnusson et al., ICML 2025)](https://proceedings.mlr.press/v267/magnusson25a.html), converted locally. [Open the generated SVG](docs/images/figure-output.svg) to inspect the model’s rendering of the plot and legend.

## Run on your Mac

1. Download and unzip the project on an Apple Silicon Mac. Double-click **Run.command** in Finder. You can also run `bash Run.command` from the extracted folder.
2. The first launch installs the pinned Python environment and downloads the **6.67 GB BF16 checkpoint**. Allow 16 GB of free disk space for setup. If the download stops, run the launcher again to resume.
3. Keep the terminal open, visit **[127.0.0.1:7861](http://127.0.0.1:7861/)**, drop in an image, and click **Generate SVG**. When it finishes, choose **Download SVG**.

After setup you can work offline. Press **Ctrl-C** in the launcher terminal to stop the service.

## Inside the workbench

![A live conversion in the dark workbench, with the task queue, GPU memory, CPU and GPU utilization, and token generation charts](docs/images/workbench.webp)

- Switch between the **Original** image and the padded **Model input**. Click either image to fit it to the viewer or inspect it at 100%.
- Watch the **Preview** or read the streamed **Source**. While the model defines reusable colors and shapes, the preview shows gradient swatches and individual components. It switches to the drawing when the model places shapes on the canvas. Copy the SVG, download it at the original image dimensions, or export a GIF of the drawing process.
- Use **Queue** to cancel a waiting or active job. Expand **Performance dashboards** to see the **System** and **Generation** panels. They sample device-wide GPU memory, CPU and GPU utilization, decoding speed, and token count once per second.

## Command line

```sh
bash Run.command examples/mountains.png mountains.svg
```

The CLI reuses the running model when available. Omit the output path to save the SVG beside the input image.

## Model and performance

The full checkpoint contains 3.34B parameters, with about 0.5B active per decoding step. The default greedy decoder uses a Q4 index to shortlist candidates and scores them with the original BF16 weights. To use the full vocabulary projection, stop the service and restart it with `SVG_SCREENED_HEAD=0 bash Run.command`. Checkpoint hashes are in [bf16.sha256](bf16.sha256), and Python dependencies are pinned in [uv.lock](uv.lock).

Single runs on an Apple M5 with 16 GB of unified memory are shown below. Decode speed measures token generation after the first token. Overall speed also includes image encoding and prompt processing.

| Input | Output tokens | Decode speed | Overall speed |
| --- | ---: | ---: | ---: |
| Mountain badge, 600 × 600 | 521 | 101.58 tok/s | 54.83 tok/s |
| Research figure, 2006 × 1208 | 12,231 | 64.25 tok/s | 61.4 tok/s |

## Credits and license

The model is [Baidu Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c). The Mac runtime uses [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) and [Apple MLX](https://github.com/ml-explore/mlx). The streaming preview and GIF exporter are adapted from the [upstream demo](https://unlimited-svg.github.io/demo/). See the [MIT license](LICENSE) and [third-party notices](assets/NOTICE.md).
