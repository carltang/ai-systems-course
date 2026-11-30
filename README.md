# AI 系统：从深度学习原理到 GPU 与分布式训练

一门讲清原理的课：训练的一步在机器里到底经过了什么，慢的时候慢在哪里，怎样从现象一层层追到原因。从神经网络和 PyTorch 讲起，经过 GPU 与 CUDA、算子与 kernel、高速互联、NCCL，到分布式训练；集群、推理和强化学习三个部分是选读。

这是这门课的静态网页版：45 个单元的讲解和配图，只读，可离线阅读。打开 `index.html` 即可；放到 GitHub Pages 之类的静态托管上就能用链接访问。英文版在 `en/` 下，每页顶部可以切换语言。

页面由课程的源文件生成，不要直接改这里的 HTML；来历和需要留心的地方见 `about.html`。

`labs/` 里是课程的 GPU 实验：脚本，以及在 B300 上跑出的原始结果。

这门课由 Zongyao Tang 在 Claude 协助下编写，用于自学和提升，难免有错误。发现问题欢迎在 issues 里提出，或发邮件到 zytangster [at] gmail.com。

现在是 1.19 版（2026-11-30），历次更新见 `CHANGELOG.md`。

Zongyao Tang、Claude 编著。© 2026 Zongyao Tang，以 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans) 许可分享：须署名、不得商用、改编后以同样的许可分享。

## AI Systems: From Deep Learning Principles to GPUs and Distributed Training

A course that explains the principles: what one training step actually goes through inside the machine, where it is slow when it is slow, and how to trace a symptom layer by layer to its cause. It starts from neural networks and PyTorch, and goes through GPUs and CUDA, operators and kernels, high-speed interconnects and NCCL, to distributed training; the three parts on clusters, inference and reinforcement learning are optional.

The English edition is in `en/`: the same 45 units, drawings and demos, translated by AI (Anthropic's Claude) from the Chinese edition, which is the reference. The pages are generated from the course's sources; please do not edit the HTML here. See `en/about.html` for how the course came about.

`labs/` holds the course's GPU labs: the scripts, and the raw results they gave on a B300.

The course was written by Zongyao Tang with the help of Claude, for his own study, and errors are unavoidable. Please report problems in the issues, or email zytangster [at] gmail.com.

This is version 1.19 (2026-11-30); `CHANGELOG.md` lists every update.

By Zongyao Tang & Claude. © 2026 Zongyao Tang, shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): attribution, non-commercial, share alike.
