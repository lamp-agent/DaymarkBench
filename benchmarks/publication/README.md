# Check a published edition

[Stable release](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0) · [Public board](https://lamp-agent.github.io/DaymarkBench/#leaderboard) · [中文](#核对公开发行版)

This archive records the stable SDK and the first public board. The live board changes as new results arrive. [release.txt](release.txt) and [site.txt](site.txt) are the exact checksum lists from the release and the archived site.

## Check every candidate attachment

Start with a trusted Git checkout of [v2.0.0rc1](https://github.com/lamp-agent/DaymarkBench/tree/v2.0.0rc1)
and a clean Python 3.12 virtual environment. Install inside that environment
because the isolated builder ignores user-site packages. Put all 21 named attachments from the
[candidate release](https://github.com/lamp-agent/DaymarkBench/releases/tag/v2.0.0rc1)
in an empty directory. Include the checksum list and the project's
`DaymarkBench-2.0.0rc1.zip`. Leave GitHub's two automatic source archives out.
Keep the original filenames. The second command accepts a different folder path.

```console
python -m pip install --only-binary=:all: --no-deps --require-hashes -r benchmarks/publication/build.txt
python -m benchmarks.publication.rebuild downloads
```

After setup this works offline. It rebuilds the source archive from Git,
the wheel, six reports and the research materials in a temporary directory.
It compares each attachment byte for byte and computes the checksum list from
the local build. It reads downloaded files as bytes without unpacking them.
Add `--pages archived-pages` to compare the files of a site snapshot with the
rebuilt offline site. A later leaderboard update can change the live site.
Use an extracted copy of `DaymarkBench-Results.zip` including `.nojekyll`, or
preserve line endings when cloning the site, especially on Windows.

```console
git -c core.autocrlf=false clone --single-branch --branch gh-pages https://github.com/lamp-agent/DaymarkBench.git archived-pages
```

The PDF check here compares the downloaded paper with the Git copy. Use
the [rendering instructions](../../paper/README.md) to recreate the paper and figures.
To check just the [dataset](../dataset/README.md) or [study kits](../../docs/independent-evaluation.md),
use their individual instructions.

## Rebuild a wheel from source

Use the source tree for the edition you want to check. In a clean Python 3.12 environment, install the pinned build tool once. From the repository root, run the second command to write the local wheel. For the third command, replace `downloads/your-wheel.whl` with the wheel you received.

```console
python -m pip install --only-binary=:all: --no-deps --require-hashes -r benchmarks/publication/build.txt
python -m benchmarks.publication.wheel --out runs/wheel
python -m benchmarks.publication.wheel --verify downloads/your-wheel.whl
```

The last two commands work offline. They copy the SDK sources into a temporary directory, run setuptools, check every packaged module and data file, normalize metadata line endings and rebuild RECORD and ZIP headers. Verification compares the entire download as bytes without installing it. The release build uses the same procedure on Windows and Linux. Ordinary installations with pip do not need this builder. Use the archived checksums below for the earlier 1.9.0 wheel.

## Replay offline

Download three files from v1.9.0 into the same folder, keeping their original names.

- [Python wheel](https://github.com/lamp-agent/DaymarkBench/releases/download/v1.9.0/daymarkbench-1.9.0-py3-none-any.whl)
- [Published results](https://github.com/lamp-agent/DaymarkBench/releases/download/v1.9.0/DaymarkBench-Results.zip)
- [Release checksums](https://github.com/lamp-agent/DaymarkBench/releases/download/v1.9.0/DaymarkBench-1.9.0-SHA256SUMS.txt)

Run from the current repository root with Python 3.10 or later. Replace `downloads` with that folder.

```console
python -m benchmarks.publication
python -m benchmarks.publication --downloads downloads
```

The first command checks the archived checksum lists. The second checks the downloaded files, package metadata, command entry point, ten site files, and all 71 rows as one scoreboard. It reads the archives without installing the wheel or executing it. Neither command contacts a server.

To compare the published site with the release as well, download [the archived Pages revision](https://github.com/lamp-agent/DaymarkBench/tree/70b7b91e0516e5f48be34db2abe9cc2366f05ede) and supply its root directory.

```console
python -m benchmarks.publication --downloads downloads --pages archived-pages
```

The [SDK revision](https://github.com/lamp-agent/DaymarkBench/tree/844043f30f2aa7ef253ba8e586b9c7262eca4c82) and the Pages revision differ because the website publishes just the report. An offline check identifies those bytes. Open the public board to check current availability.

## 核对公开发行版

请在 Python 3.12 虚拟环境中安装构建工具。隔离进程无法读取用户目录下通过 `--user` 安装的工具。核对网站时可直接解压 `DaymarkBench-Results.zip`，保留 `.nojekyll`。从 Windows 克隆网站时按上方的 Git 示例保留换行符。

**一次核对候选版的全部附件**　准备受信任的 `v2.0.0rc1` Git 检出目录和单独的 Python 3.12 环境。把发布页的 21 个附件原样放入空目录 `downloads`，包括校验清单和项目打包的 `DaymarkBench-2.0.0rc1.zip`。GitHub 额外生成的两份 Source code 压缩包放在目录外。在源码根目录执行[上面的两条命令](#check-every-candidate-attachment)。第一条安装固定版本的构建工具，之后可以离线操作。

第二条从本地源码重建全部附件并逐字节比较，无需解压或安装下载文件。加上 `--pages archived-pages` 还可以对照同期的网站副本。核对论文时，程序比较下载的 PDF 和源码仓库里的文件。要从稿件重新生成论文和配图，请按[论文导读](../../paper/README.zh-CN.md)操作。

**从源码重建 wheel**　从 2.0 候选版起，可以在对应版本源码根目录按[上面的构建步骤](#rebuild-a-wheel-from-source)核对安装包。建议单独准备 Python 3.12 环境。第一条命令安装指定版本的构建工具，之后可以离线操作。第二条生成 wheel，第三条中的路径换成下载的原包。程序在临时目录里打包，核对模块和数据文件，统一元数据换行、内容清单和 ZIP 文件头，再逐字节比较，无需安装收到的 wheel。

**核对 1.9.0 稳定版**　这里保留了稳定版 SDK 和第一版公开榜单的校验文件。实时榜单会随新结果更新。要核对当时发布的内容，请下载[离线核验](#replay-offline)列出的三个文件，保留文件名，放在同一目录。

使用 Python 3.10 或更高版本，在当前源码根目录运行该节的两条命令。第一条核对仓库中的两份清单。第二条加上 `--downloads`，核对下载文件的摘要、包信息、命令入口、十份站点文件及整个 71 行的榜单。程序只读压缩包，全程离线。

还可用 `--pages` 指定上面链接的历史站点根目录，逐项与发行版比对。当前在线访问情况请直接打开[榜单](https://lamp-agent.github.io/DaymarkBench/#leaderboard?lang=zh)。
