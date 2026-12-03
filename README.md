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

![Live Q8 performance curves showing CPU and GPU utilization, unified memory in use, decode rate and cumulative tokens](docs/images/frog-mug-q8-telemetry.png)

This is the live dashboard while Q8 drew the frog. At the captured sample it was generating 131.9 tok/s. The completed run averaged 126.5 tok/s across 1,881 output tokens. [Open the full workbench with the original image, SVG and charts](docs/images/frog-mug-q8-workbench.jpg).

The hamster replay at the top is a saved BF16 run on a 16 GB Apple M5. Greedy decoding missed the hamster’s pink cheeks. Setting **Temperature** to **0.25** kept both cheeks, the leaf bow and the strawberry seeds. That run produced 3,431 tokens at 78.04 tok/s and took 66.8 seconds including image processing. [Workbench screenshot](docs/images/strawberry-hamster-workbench.jpg) · [Original PNG](examples/strawberry-hamster.png) · [Generated SVG](examples/strawberry-hamster.svg) · [Pixel difference ×4](docs/images/strawberry-hamster-difference.png).

To make this replay, choose **Strawberry hamster** in **Example**, click **Export GIF**, then set **6 seconds**, **960 px** and **10 fps**. The replay follows the drawing order in the finished SVG. The MP4 above is a video copy of this export.

While a new image is generating, switch between **Preview** and **Source** to see the paths arrive. **Queue** lets you cancel a waiting or active job. Expand **Performance dashboards** to see CPU and GPU utilization, GPU use of unified memory, and the token rate over time.

## Model and performance

I ran each image three times per weight version on a 16 GB Apple M5 using greedy decoding. The model was loaded before timing. The table shows medians, with the slowest–fastest decode rate below each median. Decode speed covers the interval between the first and last tokens. Total time includes image encoding and prompt prefill. Click a thumbnail to open the original PNG or the full SVG.

| Input PNG | Generated SVG | Weights | Output tokens | Decode (tok/s) | First token | Total time |
| :---: | :---: | --- | ---: | ---: | ---: | ---: |
| [<img src="docs/images/benchmark/validation-accuracy-input.png" width="132" alt="Accuracy chart input PNG">](examples/validation-accuracy.png)<br>Accuracy chart | [<img src="docs/images/benchmark/validation-accuracy-output.png" width="132" alt="Accuracy chart generated with BF16">](examples/validation-accuracy.svg) | BF16 | 983 | **89.1**<br><sub>64.8–91.9</sub> | 8.9 s | 19.6 s |
| [<img src="docs/images/benchmark/validation-accuracy-input.png" width="132" alt="Accuracy chart input PNG">](examples/validation-accuracy.png)<br>Accuracy chart | [<img src="docs/images/benchmark/validation-accuracy-q8-output.png" width="132" alt="Accuracy chart generated with Q8">](examples/variants/validation-accuracy-q8.svg) | Q8 | 916 | **141.0**<br><sub>113.9–151.6</sub> | 3.3 s | 9.8 s |
| [<img src="docs/images/benchmark/validation-accuracy-input.png" width="132" alt="Accuracy chart input PNG">](examples/validation-accuracy.png)<br>Accuracy chart | [<img src="docs/images/benchmark/validation-accuracy-q4-output.png" width="132" alt="Accuracy chart generated with Q4">](examples/variants/validation-accuracy-q4.svg) | Q4 mixed | 871 | **147.0**<br><sub>140.0–151.6</sub> | 2.8 s | 8.7 s |
| [<img src="docs/images/benchmark/frog-mug-input.png" width="132" alt="Frog in a mug input PNG">](examples/frog-mug.png)<br>Frog in a mug | [<img src="docs/images/benchmark/frog-mug-output.png" width="132" alt="Frog in a mug generated with BF16">](examples/frog-mug.svg) | BF16 | 1,446 | **70.8**<br><sub>49.5–93.1</sub> | 17.9 s | 36.9 s |
| [<img src="docs/images/benchmark/frog-mug-input.png" width="132" alt="Frog in a mug input PNG">](examples/frog-mug.png)<br>Frog in a mug | [<img src="docs/images/benchmark/frog-mug-q8-output.png" width="132" alt="Frog in a mug generated with Q8">](examples/variants/frog-mug-q8.svg) | Q8 | 1,881 | **116.0**<br><sub>102.8–143.5</sub> | 2.8 s | 19.3 s |
| [<img src="docs/images/benchmark/frog-mug-input.png" width="132" alt="Frog in a mug input PNG">](examples/frog-mug.png)<br>Frog in a mug | [<img src="docs/images/benchmark/frog-mug-q4-output.png" width="132" alt="Frog in a mug generated with Q4">](examples/variants/frog-mug-q4.svg) | Q4 mixed | 1,353 | **139.2**<br><sub>127.7–140.4</sub> | 2.1 s | 11.7 s |

An earlier BF16 run on the same frog reached **109.09 decode tok/s**. It produced the same 1,446 tokens and a byte-identical SVG. In the three-run comparison above, the frog measured 49.5, 93.1 and 70.8 tok/s in run order. The timing records do not establish what caused the variation.

On these inputs Q8 decoded 1.58× as fast as BF16 for the chart and 1.64× for the frog. The fastest complete Q8 run reached 151.6 tok/s. On the frog, mixed Q4 produced 1,353 tokens and finished in 11.7 s, compared with 1,881 tokens and 19.3 s for Q8. All three kept the mug handle and the frog’s expression. On the chart, all three changed the orange square markers to circles, and Q8 moved the title to the left.

The model has 3.34B parameters, about 0.5B active per decoding step. The [original BF16 checkpoint](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c) and the [8-bit MLX checkpoint](https://huggingface.co/anionex/Unlimited-SVG-MLX-Q8/tree/2825b70df2c378b2cf2339568e9ed8731ccfa820) share the same source weights. The [mixed Q4 checkpoint](https://huggingface.co/Xylolabs/Unlimited-SVG-MLX-4bit/tree/020c7dc41b7843b4e2b2a7c9ad3ac73e8aca1882) uses 4-bit routed experts, 8-bit attention, shared experts, token embedding and output head, and BF16 vision weights. In the default greedy path, the MLX engine uses a candidate shortlist for the output projection. Set `SVG_SCREENED_HEAD=0` when starting the service to use the full vocabulary projection. [BF16 hashes](bf16.sha256) · [Q8 hashes](q8.sha256) · [Q4 hashes](q4.sha256) · [Pinned dependencies](uv.lock).

On two earlier BF16 comparisons, enabling the shortlist raised decode speed from 78.04 to 101.58 tok/s on a 521-token badge and from 74.95 to 105.19 tok/s on a 154-token icon. Both settings produced byte-identical SVGs for each of those inputs.

### Earlier BF16 single runs

| Input PNG | Generated SVG | Example | Output tokens | Decode speed |
| :---: | :---: | --- | ---: | ---: |
| [<img src="docs/images/benchmark/scarf-penguin-input.png" width="132" alt="Scarf penguin PNG">](examples/scarf-penguin.png) | [<img src="docs/images/benchmark/scarf-penguin-output.png" width="132" alt="Scarf penguin SVG">](examples/scarf-penguin.svg) | Scarf penguin | 2,854 | 107.26 tok/s |
| [<img src="docs/images/benchmark/frog-mug-input.png" width="132" alt="Frog in a mug PNG">](examples/frog-mug.png) | [<img src="docs/images/benchmark/frog-mug-output.png" width="132" alt="Frog in a mug SVG">](examples/frog-mug.svg) | Frog in a mug | 1,446 | 109.09 tok/s |
| [<img src="docs/images/benchmark/toy-rocket-input.png" width="132" alt="Toy rocket PNG">](examples/toy-rocket.png) | [<img src="docs/images/benchmark/toy-rocket-output.png" width="132" alt="Toy rocket SVG">](examples/toy-rocket.svg) | Toy rocket | 1,976 | 110.53 tok/s |
| [<img src="docs/images/benchmark/tangerine-cat-input.png" width="132" alt="Tangerine cat PNG">](assets/tangerine-cat.png) | [<img src="docs/images/benchmark/tangerine-cat-output.png" width="132" alt="Tangerine cat SVG">](assets/tangerine-cat.svg) | Tangerine cat | 1,573 | 67.0 tok/s |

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
