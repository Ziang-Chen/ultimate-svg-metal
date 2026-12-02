# Unlimited-SVG for Apple Silicon

在 Mac 上把位图转成可编辑的 SVG。浏览器负责预览和导出，百度 Unlimited-SVG 在本机通过 Apple MLX 和 Metal 推理。图片和生成结果保存在本机。

## 启动

1. [下载源码 ZIP](https://github.com/Ziang-Chen/ultimate-svg-metal/archive/refs/heads/main.zip)，解压后双击 `Run.command`。
2. 首次启动会安装 Python 环境、下载并校验 6.67 GB 的原始 BF16 权重。请预留 16 GB 可用磁盘空间。下载中断后可重新运行。
3. 保持终端打开，进入[本机工作台](http://127.0.0.1:7861/)，拖入图片，点击 **Generate SVG**。在终端按 Ctrl-C 可关闭服务。

需要 Apple Silicon Mac 和原生 arm64 终端。也可以在解压目录执行 `bash Run.command`。安装完成后可离线使用。

## 工作台

- **Original / Model input** 切换原图和模型实际接收的 2048 × 2048 输入。点开大图，用 **Fit** 查看全图，或按 **100%** 平移检查细节。
- **Preview / Source** 实时查看矢量图和 SVG 源码。完成后可复制源码、按原图尺寸下载 SVG，或导出绘制过程的 GIF。
- **Queue** 显示共用这台 Mac 的任务。可取消排队项，也可停止当前生成。
- **System / Generation** 每秒刷新整机 CPU、GPU 利用率、GPU 在用统一内存，以及任务的解码速率和累计输出 token。

## 命令行

```sh
bash Run.command examples/mountains.png mountains.svg
```

命令行会复用已运行的服务，也可单独加载模型。省略输出路径时，SVG 保存在输入图片旁。

## 模型和性能

[Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG/tree/b639846504cd82058351bd2db65da17c4a848b6c) 每个解码 token 激活约 0.5B 参数，完整检查点含 3.34B 个参数。默认使用贪心解码，辅助 Q4 索引筛选候选词，原始 BF16 权重负责最终打分。用 `SVG_SCREENED_HEAD=0 bash Run.command` 重启服务可切换到完整词表投影。

Apple M5、16 GB 统一内存上的单次实测如下。解码速率从首个输出 token 起算，整体速率包含图像编码和预填充。

| 输入 | 输出 token | 解码速率 | 整体速率 |
| --- | ---: | ---: | ---: |
| 山景徽章，600 × 600 | 521 | 101.58 tok/s | 54.83 tok/s |
| 论文图表，2006 × 1208 | 12,231 | 64.25 tok/s | 61.4 tok/s |

权重缓存位于 `~/Library/Caches/unlimited-svg-mac/`。模型文件摘要见 `bf16.sha256`，Python 依赖版本见 `uv.lock`。

## 许可

本项目采用 [MIT 许可](LICENSE)。推理使用 [unlimited-svg-mlx](https://github.com/Anionex/unlimited-svg-mlx) 和 [Apple MLX](https://github.com/ml-explore/mlx)。工作台沿用[官方演示](https://unlimited-svg.github.io/demo/)的预览和导出功能，第三方代码、字体和素材的许可见[来源说明](assets/NOTICE.md)。
