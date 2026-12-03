# Unlimited-SVG for Apple Silicon

Run Unlimited-SVG on your Mac with **BF16, Q8 or mixed Q4 weights**. Use the **browser workbench** to watch the SVG take shape, the **CLI** to convert a file, or the **local HTTP service** to keep a model ready for repeated jobs.

**[Download for Mac](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)** · [Run it](#run-on-your-mac) · [Compare the weights](#model-and-performance) · [Use the CLI](#command-line)

![Six-second drawing replay with the source image, SVG rendering and synchronized SVG markup](docs/images/strawberry-hamster-replay.gif)

[Download the replay as GIF](docs/images/strawberry-hamster-replay.gif) · [Watch the MP4](docs/images/strawberry-hamster-replay.mp4)

## Run on your Mac

1. Download and unzip the project on an Apple Silicon Mac. Double-click **Run.command** in Finder, or run `bash Run.command` in Terminal.
2. On first launch, choose which weights to download. **BF16** downloads Baidu’s original weights and supporting files (6.68 GB total). **Q8** downloads the community 8-bit MLX weights (3.57 GB). **Q4** downloads the mixed 4/8-bit checkpoint (2.72 GB). Choose **All versions** to install all three. Downloads resume when you run the launcher again. Leave room for the environment and temporary download files as well.
3. Keep the terminal open and visit **[127.0.0.1:7861](http://127.0.0.1:7861/)**. Drop in an image and click **Generate SVG**. Use **Download SVG** to save the result at the original image dimensions.

To add another version later, run `bash Run.command install` and select the weights you want. In the workbench, use the weight selector beside **MLX · Metal**. Finish or cancel active and queued jobs first. Switching keeps the page open, releases the current model process, then loads the selected weights. Press **Ctrl-C** in the service terminal to release the model when you're done. Once the environment and weights are installed, inference works offline.

## Inside the workbench

![Complete Mac workbench showing a retro camera next to its generated SVG, with the queue and live performance charts below](docs/images/retro-camera-workbench.jpg)

Q8 drew this camera in 7,467 tokens. It kept the orange body and teal strap and simplified the lens reflections and woven texture. This screenshot shows a repeat run with the image encoding cached. The benchmark below includes image encoding in the time to first token. Choose **Retro camera** in the workbench’s **Example** menu to inspect the saved BF16 drawing or generate your own.

The hamster replay at the top is a saved BF16 run on a 16 GB Apple M5. Greedy decoding missed the hamster’s pink cheeks. Setting **Temperature** to **0.25** kept both cheeks, the leaf bow and the strawberry seeds. That run produced 3,431 tokens at 78.04 tok/s and took 66.8 seconds including image processing. [Workbench screenshot](docs/images/strawberry-hamster-workbench.jpg) · [Original PNG](examples/strawberry-hamster.png) · [Generated SVG](examples/strawberry-hamster.svg) · [Pixel difference ×4](docs/images/strawberry-hamster-difference.png).

To make this replay, choose **Strawberry hamster** in **Example**, click **Export GIF**, then set **6 seconds**, **960 px** and **10 fps**. The replay follows the drawing order in the finished SVG. The MP4 above is a video copy of this export.

While a new image is generating, switch between **Preview** and **Source** to see the paths arrive. **Queue** lets you cancel a waiting or active job. Expand **Performance dashboards** to see CPU and GPU utilization, GPU use of unified memory, and the token rate over time.

## Model and performance

On a 16 GB Apple M5, I used the same input PNG and greedy settings across the three weights, with the model loaded before each timed conversion. Click an image to open the original PNG or the full SVG.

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
      <td align="center" valign="top"><a href="examples/scarf-penguin.png"><img src="docs/images/benchmark/scarf-penguin-input.png" width="176" alt="Scarf penguin input"></a><br><strong>Scarf penguin</strong></td>
      <td align="center" valign="top"><a href="examples/scarf-penguin.svg"><img src="docs/images/benchmark/scarf-penguin-output.png" width="176" alt="Scarf penguin drawn with BF16"></a><br><strong>107.26 tok/s</strong> · 2,854 tokens<br><sub>TTFT 2.87 s · TPOT 9.32 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/scarf-penguin-q8.svg"><img src="docs/images/benchmark/scarf-penguin-q8-output.png" width="176" alt="Scarf penguin drawn with Q8"></a><br><strong>122.87 tok/s</strong> · 2,724 tokens<br><sub>TTFT 5.25 s · TPOT 8.14 ms</sub></td>
      <td align="center" valign="top"><a href="examples/variants/scarf-penguin-q4.svg"><img src="docs/images/benchmark/scarf-penguin-q4-output.png" width="176" alt="Scarf penguin drawn with Q4"></a><br><strong>153.25 tok/s</strong> · 2,669 tokens<br><sub>TTFT 1.89 s · TPOT 6.53 ms</sub></td>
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

Decode speed is measured from the first to the last output token. TTFT is time to first token, including image encoding and prompt prefill. TPOT is the mean time per subsequent output token in milliseconds (1,000 ÷ decode tok/s).

The BF16 baselines for the lighthouse, rocket, penguin, frog and chart come from the original single runs. The rocket, penguin, frog and chart reached **104–111 tok/s**. The Q8 rocket and both quantized versions of the frog and chart show medians of three runs. Each remaining cell reports one run.

### Where Q8 spends time on the rocket

On a 16 GB Apple M5, three full Q8 conversions decoded at **142.83, 141.87 and 134.65 tok/s**. Every run produced the same 2,006-token SVG. The median is **1.28×** the December 2 BF16 run at **110.53 tok/s**. Three new BF16 runs varied from 20.38 to 78.17 tok/s and matched the original 1,976-token BF16 SVG. Each timed run used one resident model, one image, greedy decoding and a fresh image encoding.

I replayed 64 single-token steps at two points in the Q8 drawing. Each stage below includes a Metal synchronization at its end.

| Tokens already drawn | Decoder body | Vocabulary scoring |
| ---: | ---: | ---: |
| 256 | 5.88 ms | 1.23 ms |
| 1,536 | 7.55 ms | 1.32 ms |

At 200 tok/s the budget is **5 ms per token**. The decoder body alone exceeded that budget at both positions. A finer replay spent more time in the feed-forward blocks than in attention, with routed experts taking longer than shared experts. The extra synchronization in the finer replay increases the measured times.

Stock Q8 peaked at **153.53 tok/s** in the earlier projection and scheduling experiments. Packing Q/K/V and MLP projections averaged 143.81 tok/s against 144.38 for the adjacent stock runs. Compiling the packed MLP averaged 121.01 tok/s. Submitting four steps at a time gave inconsistent gains. A single-model experiment that proposed up to four tokens from earlier in the same drawing reached 86.54 tok/s and changed the SVG. [Per-run measurements and output checks](benchmarks/rocket-m5.yaml)

I also tried changing the decoder body. These are **complete Q8 rocket runs**. I reversed the order for the second pair and checked each SVG against the saved 2,006-token drawing.

| Change | Stock decode (tok/s) | Modified decode (tok/s) |
| --- | ---: | ---: |
| Fuse the selected experts’ gate, up projection and SwiGLU in Metal | 119.05, 103.33 | 112.71, 110.49 |
| Use a single-image loop with KV entries stored in token order | 146.55, 147.87 | 145.74, 140.09 |

On a fixed set of expert inputs from token 256, fusion took **2.675 ms** across eleven layers versus **2.756 ms** with stock MLX. All eleven output tensors matched. Fusion still reads the selected Q8 weights for both projections. For scale, the gate, up and down projections of the six active experts across eleven layers contain **241 MB** of weights and affine metadata per step. Actual memory traffic depends on cache reuse.

One more full run in a fresh process reached **161.12 tok/s** with stock Q8 and **153.94 tok/s** with the new KV layout. The KV change also gave mixed results across positions. At token 256 the original and new layouts took **6.19 and 6.13 ms/token**. At token 1,536 they took **6.71 and 6.78 ms/token**. The rocket, frog mug and accuracy chart all matched their saved Q8 SVGs byte for byte. Both candidates are available in the benchmark for comparison. The workbench uses the stock decoder.

To reproduce the complete conversions and the Q8 stage profile, stop the workbench and run these commands in order. The benchmark shares the workbench’s single-model lock. Each JSON line reports a measurement or an output check.

```sh
.venv/bin/python benchmarks/rocket.py bf16 --runs 3
.venv/bin/python benchmarks/rocket.py q8 --runs 3 --profile
.venv/bin/python benchmarks/decoder.py fused-experts --pairs 2
.venv/bin/python benchmarks/decoder.py sequence-kv --pairs 2
```

<details>
<summary>Repeated measurements and output differences</summary>

The camera runs in this benchmark used a fresh image encoding for each weight. Q8 decoded at 97.07 tok/s and BF16 at 65.29 tok/s (1.49×).

In a later three-run test, BF16 drew the same frog at 49.5, 93.1 and 70.8 tok/s. All three runs produced the same 1,446 tokens and a byte-identical SVG to the 109.09 tok/s baseline. New BF16 single runs produced the same SVGs at 71.92 tok/s on the toy rocket and 77.22 tok/s on the scarf penguin. The BF16 median for the chart was 89.1 tok/s across three later runs. Q8 ranged from 102.8 to 143.5 tok/s and mixed Q4 from 127.7 to 140.4 tok/s on the frog.

The mixed Q4 camera drew repeated lens outlines extending below the body, producing 19,613 tokens. On the penguin, mixed Q4 left the lower left wingtip unfilled. On the chart, all three changed the orange square markers to circles. Q8 also moved the title to the left.

</details>

The model has 3.34B parameters, about 0.5B active per decoding step. The [original BF16 checkpoint](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c) and the [8-bit MLX checkpoint](https://huggingface.co/anionex/Unlimited-SVG-MLX-Q8/tree/2825b70df2c378b2cf2339568e9ed8731ccfa820) share the same source weights. The [mixed Q4 checkpoint](https://huggingface.co/Xylolabs/Unlimited-SVG-MLX-4bit/tree/020c7dc41b7843b4e2b2a7c9ad3ac73e8aca1882) uses 4-bit routed experts, 8-bit attention, shared experts, token embedding and output head, and BF16 vision weights. In the default greedy path, the MLX engine uses a candidate shortlist for the output projection. Set `SVG_SCREENED_HEAD=0` when starting the service to use the full vocabulary projection. [BF16 hashes](bf16.sha256) · [Q8 hashes](q8.sha256) · [Q4 hashes](q4.sha256) · [Pinned dependencies](uv.lock).

Both BF16 and Q8 use a 4-bit index to shortlist vocabulary candidates, rescore those candidates with their respective output weights, and emit one token per decoding step. The 6.68 GB and 3.57 GB downloads include the whole model. A decoding step reads only the active experts and also spends time on attention, KV-cache access and kernel launches. Halving the download size therefore does not predict a twofold gain in decode speed.

On two earlier BF16 comparisons, enabling the shortlist raised decode speed from 78.04 to 101.58 tok/s on a 521-token badge and from 74.95 to 105.19 tok/s on a 154-token icon. Both settings produced byte-identical SVGs for each of those inputs.

<details>
<summary>Earlier BF16 runs on three stickers</summary>

Each link opens the SVG produced by that run. The earlier tangerine cat took 1,573 tokens at 67.0 tok/s. [Input PNG](assets/tangerine-cat.png) · [BF16 SVG](assets/tangerine-cat.svg).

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
bash Run.command install q4                          # download only the mixed Q4 weights
bash Run.command install all                         # download and verify all three versions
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
