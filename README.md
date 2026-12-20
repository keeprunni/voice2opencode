# voice2opencode

本地 WhisperLiveKit + SenseVoiceSmall 实时转写 → 通过 OpenCode API 发送到指定会话。

## 启动

窗口 1：`start_wlk.bat`（ASR 服务，`127.0.0.1:8000`）  
窗口 2：`start_voice.bat`（按住 F9 说话，松开自动发送）

首次使用：复制 `config.example.json` 为 `config.json`，把 `session_id` 填成目标会话：

```bat
.venv\Scripts\python.exe voice2oc.py --list
```

## 参数

```
--dry-run   只识别不发送
--copy      复制到剪贴板
--no-resume 只入队不触发 agent
--audio f   用音频文件测试
--list      列出会话
--auto      自动发到最近查看的会话
```

## 实测

6s 中文语音：ASR 0.95s，全链路 1.10s（RTX 5060）。

## 排错

- 连接被拒 → 先跑 `start_wlk.bat`
- 发送失败 → `opencode service status`
- ffmpeg 找不到 → 确认 `bin\ffmpeg.exe` 存在

## 依赖

- Python 3（代码中 `import` 的第三方包随环境安装）
- WhisperLiveKit（提供 `wlk` 命令）与 SenseVoiceSmall 模型
- ffmpeg（放在 `bin\ffmpeg.exe` 或加入 PATH）

## 许可

MIT
