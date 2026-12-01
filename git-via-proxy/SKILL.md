---
name: git-via-proxy
description: >-
  命令行 git pull/push 走 ClashX 系统代理（127.0.0.1:7890）。用户说"切代理拉代码"、
  "走代理 pull/push"、"git 太慢用代理"、"GitHub 直连慢"时使用。
  SSH remote 走 ssh.github.com:443 + HostKeyAlias；HTTPS remote 用 -c http.proxy。
  代理只通过单条命令的参数注入，不改任何 git/ssh 配置文件。
---

# git 走 ClashX 代理

命令行 git 不读 macOS 系统代理设置（ClashX「系统代理」只是往 scutil 里写 127.0.0.1:7890，
git 的 libcurl 和 openssh 都不认）。要让 git 走代理，必须显式把流量指过去。
本机实测：直连 ≈17 KiB/s，走代理 ≈3.3 MiB/s。

## 做

先 `git remote -v` 看协议，再选路径。

### SSH remote（`git@github.com:owner/repo.git`）—— 主路径

代理普遍封 22 端口（实测连接 0.2s 内被断，报 `Connection closed by UNKNOWN port 65535`），
必须走 GitHub 官方的 SSH over 443：

```bash
GIT_SSH_COMMAND="ssh -o ProxyCommand='nc -X connect -x 127.0.0.1:7890 %h %p' \
  -o Hostname=ssh.github.com -o Port=443 -o HostKeyAlias=github.com \
  -o ConnectTimeout=20" git pull
```

push 用同一条 `GIT_SSH_COMMAND` 前缀，把命令换成 `git push` 即可。

- `HostKeyAlias=github.com` 必须带：带 `Hostname` 重写时 ssh 按 `ssh.github.com` 查
  known_hosts，没这个条目会报 `Host key verification failed`；用别名命中用户已钉好的
  `github.com` 官方条目。
- 若 known_hosts 连 `github.com` 都没有，先按官方指纹核验再加条目再连。指纹
  （docs.github.com「GitHub's SSH key fingerprints」）：
  `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`（Ed25519）、
  `SHA256:p2QAMXNIC1TJYWeIOttrVc98/R1BUFWu3/LiyKgUfQM`（ECDSA）、
  `SHA256:uNiVztksCsDhcc0u9e8BujQXVUpKZIDTMczCvj3tD2s`（RSA）。
- 主机密钥对不上时停下报告，绝不绕过验证。

### HTTPS remote（`https://github.com/owner/repo.git`）

```bash
git -c http.proxy=http://127.0.0.1:7890 pull
git -c http.proxy=http://127.0.0.1:7890 push
```

- 网络层实测通过（公开仓 `ls-remote` 约 1.4s）。私有仓需要 HTTPS 凭证（PAT 或
  osxkeychain）；非交互环境没凭证会报 `could not read Username`——这时改走上面的
  SSH 路径，不要往命令里塞用户名密码。
- `-c` 只对这一条命令生效；clone 同理。

### 跑之前

- 确认代理在监听：`nc -z -G 3 127.0.0.1 7890`。
- ClashX 开着增强模式（TUN）时流量已被全局接管，加参数多余（但无害）。
- pull 被 `.DS_Store` 之类本地脏文件挡住时，先 `git status` 给用户看是什么文件，
  确认是 Finder 垃圾再 restore；真实改动要 stash 或问用户，不要擅自丢弃。

## 不要

- 不要 `git config --global http.proxy …` 或写 `~/.ssh/config`——代理是临时的，
  必须用 `-c` / 环境变量单命令生效。
- 不要让 SSH 走 22 端口过代理（实测秒断）；看到
  `Connection closed by UNKNOWN port 65535` 就是 22 被封，换 443 路径，不要原地重试。
- 不要用 `StrictHostKeyChecking=no` 或 `UserKnownHostsFile=/dev/null` 跳过主机密钥校验。
- 不要把代理设置持久化——本技能的约定就是零配置写入，命令结束即失效。
