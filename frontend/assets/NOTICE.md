# Third-party notices

The workbench’s streaming preview, NDJSON reader, and GIF replay and export tools are adapted from the [Unlimited-SVG demo](https://unlimited-svg.github.io/demo/) and [Baidu’s MIT-licensed Space](https://huggingface.co/spaces/baidu/Unlimited-SVG/tree/26401bcbcfcdb0a32b256027873004cbce25fb89/web/static). The upstream license is included in [Baidu-LICENSE.txt](Baidu-LICENSE.txt).

The example PNGs are the inputs used for the saved runs. The workbench labels each saved run with its weight version. Riviera regatta was generated with Q8. Moonlit regatta is an edited version of that drawing. The benchmark SVGs ending in `-q8.svg` or `-q4.svg` were generated locally with the [Anionex Q8 checkpoint](https://huggingface.co/anionex/Unlimited-SVG-MLX-Q8) or the [Xylolabs mixed Q4 checkpoint](https://huggingface.co/Xylolabs/Unlimited-SVG-MLX-4bit), respectively. The PNG output thumbnails are raster previews of those linked SVG files.

Archivo and Noto are distributed under the SIL Open Font License. License texts are included [for Archivo](archivo-OFL.txt) and [for Noto](gif-export/vendor/noto-thai-OFL.txt). The GIF encoder and fflate retain their MIT notices in their source files.
