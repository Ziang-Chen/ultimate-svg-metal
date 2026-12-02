# Unlimited-SVG for Apple Silicon

Turn a bitmap into an editable SVG on your Mac. The web workbench streams the drawing as Baidu’s Unlimited-SVG model runs locally on Apple MLX and Metal.

**[Download for Mac](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)** · Unzip, double-click **Run.command**, then open the [local workbench](http://127.0.0.1:7861/).

![Completed conversion in the local workbench, with the tangerine cat sticker on the left and its generated SVG on the right](docs/images/workbench-sticker.jpg)

This 1,254 × 1,254 sticker took **41.2 seconds** on an Apple M5 with 16 GB of unified memory. The model produced **1,573 tokens at 67.0 tok/s** during decoding. [Inspect the generated SVG](assets/tangerine-cat.svg).

## Run on your Mac

1. Download and unzip the project on an Apple Silicon Mac. Double-click **Run.command** in Finder. You can also run `bash Run.command` from the extracted folder.
2. The first launch installs the pinned Python environment and downloads the **6.67 GB BF16 checkpoint**. Allow 16 GB of free disk space for setup. If the download stops, run the launcher again to resume.
3. Keep the terminal open, visit **[127.0.0.1:7861](http://127.0.0.1:7861/)**, drop in an image, and click **Generate SVG**. When it finishes, choose **Download SVG**.

After setup you can work offline. Press **Ctrl-C** in the launcher terminal to stop the service.

## Inside the workbench

- Switch between the **Original** image and the padded **Model input**. Click either image to fit it to the viewer or inspect it at 100%.
- Watch the **Preview** or read the streamed **Source**. While the model defines reusable colors and shapes, the preview shows gradient swatches and individual components. It switches to the drawing when the model places shapes on the canvas. Copy the SVG, download it at the original image dimensions, or export a GIF of the drawing process.
- Use **Queue** to cancel a waiting or active job. Expand **Performance dashboards** to see the **System** and **Generation** panels. They sample device-wide GPU memory, CPU and GPU utilization, decoding speed, and token count once per second.

## Command line

```sh
bash Run.command assets/tangerine-cat.png cat.svg
```

The CLI reuses the running model when available. Omit the output path to save the SVG beside the input image.

## Model and performance

Selected completed conversions within 10% of 70 tok/s on an Apple M5 with 16 GB of unified memory. Each row pairs the input PNG with the SVG from that run. Click either image for the full-size file.

| Example | Input PNG | Generated SVG | Decoder | Output tokens | Avg. decode speed |
| --- | :---: | :---: | --- | ---: | ---: |
| Tangerine cat | [<img src="assets/tangerine-cat.png" width="90" alt="Tangerine cat input">](assets/tangerine-cat.png) | [<img src="assets/tangerine-cat.svg" width="90" alt="Tangerine cat output">](assets/tangerine-cat.svg) | Default greedy | 1,573 | **67.0 tok/s** |
| Mountain icon | [<img src="examples/mountains.png" width="90" alt="Mountain icon input">](examples/mountains.png) | [<img src="examples/mountains.svg" width="90" alt="Mountain icon output">](examples/mountains.svg) | Full-vocabulary greedy | 154 | **74.95 tok/s** |

The server measures decode speed from the first output token to the last, using `(output tokens − 1) / elapsed decoding seconds`. The timer excludes image encoding and prefill. The live dashboard shows one-second intervals.

[Browse the runnable PNG and SVG examples](examples).

The checkpoint contains 3.34B parameters, with about 0.5B active per decoding step. The default decoder shortlists candidates with a Q4 index and scores them with the original BF16 weights. For full vocabulary projection, restart with `SVG_SCREENED_HEAD=0 bash Run.command`. [Checkpoint hashes](bf16.sha256) · [Pinned dependencies](uv.lock).

## Credits and license

The model is [Baidu Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c). The Mac runtime uses [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) and [Apple MLX](https://github.com/ml-explore/mlx). The streaming preview and GIF exporter are adapted from the [upstream demo](https://unlimited-svg.github.io/demo/). See the [MIT license](LICENSE) and [third-party notices](assets/NOTICE.md).
