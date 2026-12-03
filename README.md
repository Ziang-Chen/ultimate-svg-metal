# Unlimited-SVG for Apple Silicon

Generate SVGs on your Mac, then **edit individual layers** in the browser. Click a shape to recolor, move, rotate, stretch or skew it. You can also type the same edit as a command. Generation runs on Metal with **BF16, Q8 or mixed Q4** weights through the **workbench**, **CLI** or **local HTTP service**.

On a 16 GB Apple M5, all three weights decoded fastest on the toy rocket in the benchmarks below. **BF16 110.53 tok/s** · **Q8 141.87 tok/s** · **mixed Q4 155.45 tok/s**.

[Quick start](#run-on-your-mac) · [Layer editor](#inside-the-workbench) · [Benchmarks](#model-and-performance) · [CLI](#command-line) · [Credits](#credits-and-license)

![A strawberry hamster drawn in SVG, with the original image and SVG source alongside](docs/images/strawberry-hamster-replay.gif)

**Generate.** Watch the BF16 model draw the strawberry hamster, with the input, vector preview and SVG source side by side.

![A Riviera poster drawn layer by layer, then edited into a moonlit harbor with four white sails](docs/images/regatta-draw-and-edit.gif)

**Edit.** The Q8 drawing appears layer by layer. Then the editor turns the sun into a crescent, lights the harbor windows and adds a fourth sail. The text field shows each edit. [Full edit recording (MP4)](docs/images/moonlit-regatta-edit.mp4) · [Original PNG](examples/riviera-regatta.png) · [Daylight SVG](examples/riviera-regatta.svg) · [Moonlit SVG](examples/moonlit-regatta.svg)

## Run on your Mac

1. [Download the ZIP](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip), unzip it and double-click **Run.command**. From Terminal, run `bash Run.command` in the project folder.
2. Choose **BF16** (6.68 GB), **Q8** (3.57 GB), **mixed Q4** (2.72 GB) or **All versions**. The launcher downloads and verifies the weights. After installation, inference works offline.
3. Open the [local workbench](http://127.0.0.1:7861/), drop in an image and click **Generate SVG**. Keep the terminal open. When the queue is empty, you can switch weights in the workbench. **Ctrl-C** in the service terminal releases the model.

## Inside the workbench

![The original orange camera and its generated SVG above the layer editor, job queue and performance dashboards](docs/images/retro-camera-layer-editor.jpg)

Choose **Riviera regatta** to edit the daytime drawing or **Moonlit regatta · edited** to start with the night scene. Click a sail to select its outline. Drag to move it, use **Scale / stretch**, **Rotate** or **Skew** to change its shape, or type `Recolor main-sail to ivory`. Each gesture updates the text command below the canvas. **Undo** steps back one edit.

## Model and performance

I ran these conversions on a **16 GB Apple M5** with the weights loaded and greedy decoding. Each thumbnail opens the original PNG or generated SVG. **tok/s** measures decoding after the first token, **TTFT** includes image encoding and prompt processing, and **TPOT** is the average time per subsequent token.

<table>
  <thead>
    <tr>
      <th scope="col" align="center">Input</th>
      <th scope="col" align="center">BF16</th>
      <th scope="col" align="center">Q8</th>
      <th scope="col" align="center">Mixed Q4</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center" valign="top"><a href="examples/retro-camera.png"><img src="docs/images/benchmark/retro-camera-input.png" width="176" alt="Retro camera input"></a><br><strong>Retro camera</strong></td>
      <td align="center" valign="top"><a href="examples/retro-camera.svg"><img src="docs/images/benchmark/retro-camera-output.png" width="176" alt="Retro camera drawn with BF16"></a><br><strong>65.29 tok/s</strong> · 7,977 tokens<br><sub>TTFT 6.02 s · TPOT 15.32 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/retro-camera-q8.svg"><img src="docs/images/benchmark/retro-camera-q8-output.png" width="176" alt="Retro camera drawn with Q8"></a><br><strong>97.07 tok/s</strong> · 7,467 tokens<br><sub>TTFT 2.49 s · TPOT 10.30 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/retro-camera-q4.svg"><img src="docs/images/benchmark/retro-camera-q4-output.png" width="176" alt="Retro camera drawn with Q4"></a><br><strong>83.75 tok/s</strong> · 19,613 tokens<br><sub>TTFT 2.92 s · TPOT 11.94 ms</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="examples/lighthouse.png"><img src="docs/images/benchmark/lighthouse-input.png" width="176" alt="Lighthouse input"></a><br><strong>Lighthouse</strong></td>
      <td align="center" valign="top"><a href="examples/lighthouse.svg"><img src="docs/images/benchmark/lighthouse-output.png" width="176" alt="Lighthouse drawn with BF16"></a><br><strong>77.40 tok/s</strong> · 5,106 tokens<br><sub>TTFT 29.35 s · TPOT 12.92 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/lighthouse-q8.svg"><img src="docs/images/benchmark/lighthouse-q8-output.png" width="176" alt="Lighthouse drawn with Q8"></a><br><strong>102.27 tok/s</strong> · 4,423 tokens<br><sub>TTFT 5.66 s · TPOT 9.78 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/lighthouse-q4.svg"><img src="docs/images/benchmark/lighthouse-q4-output.png" width="176" alt="Lighthouse drawn with Q4"></a><br><strong>70.03 tok/s</strong> · 19,542 tokens<br><sub>TTFT 1.99 s · TPOT 14.28 ms</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="examples/toy-rocket.png"><img src="docs/images/benchmark/toy-rocket-input.png" width="176" alt="Toy rocket input"></a><br><strong>Toy rocket</strong></td>
      <td align="center" valign="top"><a href="examples/toy-rocket.svg"><img src="docs/images/benchmark/toy-rocket-output.png" width="176" alt="Toy rocket drawn with BF16"></a><br><strong>110.53 tok/s</strong> · 1,976 tokens<br><sub>TTFT 8.78 s · TPOT 9.05 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/toy-rocket-q8.svg"><img src="docs/images/benchmark/toy-rocket-q8-output.png" width="176" alt="Toy rocket drawn with Q8"></a><br><strong>141.87 tok/s</strong> · 2,006 tokens<br><sub>TTFT 2.43 s · TPOT 7.05 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/toy-rocket-q4.svg"><img src="docs/images/benchmark/toy-rocket-q4-output.png" width="176" alt="Toy rocket drawn with Q4"></a><br><strong>155.45 tok/s</strong> · 2,069 tokens<br><sub>TTFT 2.29 s · TPOT 6.43 ms</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="examples/frog-mug.png"><img src="docs/images/benchmark/frog-mug-input.png" width="176" alt="Frog in a mug input"></a><br><strong>Frog in a mug</strong></td>
      <td align="center" valign="top"><a href="examples/frog-mug.svg"><img src="docs/images/benchmark/frog-mug-output.png" width="176" alt="Frog in a mug drawn with BF16"></a><br><strong>109.09 tok/s</strong> · 1,446 tokens<br><sub>TTFT 25.04 s · TPOT 9.17 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/frog-mug-q8.svg"><img src="docs/images/benchmark/frog-mug-q8-output.png" width="176" alt="Frog in a mug drawn with Q8"></a><br><strong>115.96 tok/s</strong> · 1,881 tokens<br><sub>TTFT 2.83 s · TPOT 8.62 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/frog-mug-q4.svg"><img src="docs/images/benchmark/frog-mug-q4-output.png" width="176" alt="Frog in a mug drawn with Q4"></a><br><strong>139.17 tok/s</strong> · 1,353 tokens<br><sub>TTFT 2.06 s · TPOT 7.19 ms</sub></td>
    </tr>
    <tr>
      <td align="center" valign="top"><a href="examples/validation-accuracy.png"><img src="docs/images/benchmark/validation-accuracy-input.png" width="176" alt="Validation accuracy input"></a><br><strong>Validation accuracy</strong></td>
      <td align="center" valign="top"><a href="examples/validation-accuracy.svg"><img src="docs/images/benchmark/validation-accuracy-output.png" width="176" alt="Validation accuracy drawn with BF16"></a><br><strong>104.27 tok/s</strong> · 983 tokens<br><sub>TTFT 18.91 s · TPOT 9.59 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/validation-accuracy-q8.svg"><img src="docs/images/benchmark/validation-accuracy-q8-output.png" width="176" alt="Validation accuracy drawn with Q8"></a><br><strong>140.99 tok/s</strong> · 916 tokens<br><sub>TTFT 3.33 s · TPOT 7.09 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/validation-accuracy-q4.svg"><img src="docs/images/benchmark/validation-accuracy-q4-output.png" width="176" alt="Validation accuracy drawn with Q4"></a><br><strong>147.00 tok/s</strong> · 871 tokens<br><sub>TTFT 2.80 s · TPOT 6.80 ms</sub></td>
    </tr>
  </tbody>
</table>

The Q8 rocket and the quantized frog and chart results are medians of three runs each. The other cells report individual runs. Smaller weights can change the drawing as well as its speed. Mixed Q4 repeated lens outlines on the camera. In the workbench you can follow paths as they arrive, adjust sampling, cancel a queued or running image, expand the CPU, GPU, memory and token-rate charts, and export the drawing order as a GIF.

## Command line

Run these in the project folder. With the service running, use a second terminal for conversions.

```sh
bash Run.command install q8
bash Run.command serve --weights q8
bash Run.command convert examples/toy-rocket.png rocket.svg --weights q8
```

Use `models` to list installed weights and `switch bf16` to change the active model. The CLI reuses the service and its single-image queue. With the service stopped, a standalone conversion releases its worker after saving the SVG.

## Credits and license

The model is [Baidu Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c). The Mac runtime uses [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) and [Apple MLX](https://github.com/ml-explore/mlx). The streaming preview and GIF exporter are adapted from the [upstream demo](https://unlimited-svg.github.io/demo/). See the [MIT license](LICENSE) and [third-party notices](frontend/assets/NOTICE.md).
