## 🚀 RamnaymCloud 自动续期（GitHub Actions）

这是一个基于 GitHub Actions 的自动化脚本，用于定时登录自动续期 [RamnaymCloud](https://ramnaymcloud.com) 免费服务（23 小时一续）。

━━━━━━━━━━━━━━━━━━━━━━

### 🔐 Secrets 配置说明

| Secret 名称  | 是否必填 | 说明                                   |
|--------------|----------|----------------------------------------|
| USERNAME     | ✅ 必填  | 登录用户名或邮箱                        |
| PASSWORD     | ✅ 必填  | 登录密码                                |
| NODE_LINK    | ❌ 可选  | 代理节点链接（vless/vmess/trojan/ss 等），挂代理过 CF 盾，不填直连 |
| SERVICE_ID（Variables 里加）   | ❌ 可选  | 服务 ID，不填默认 2958                  |
| RENEW_WITHIN_HOURS | ❌ 可选 | 剩余不足多少小时才续，不填默认 7   |
| TG_BOT_TOKEN | ❌ 可选  | Telegram Bot Token（用于发送通知）      |
| TG_CHAT_ID   | ❌ 可选  | Telegram Chat ID（接收通知的用户或群组）|

━━━━━━━━━━━━━━━━━━━━━━

## 部署步骤
1：fork 本项目，在 actions 菜单允许工作流

2：在 `setting` ➡ `secrets and variables` ➡ `Actions` 里添加上方必填的 secrets

3：去 actions 菜单手动试运行工作流，确认能登录并续期

## 注意事项
* 必填变量必须要填写
* 默认每 6 小时检查一次，剩余多于 7 小时自动跳过（续期是重置到约 24h、不是叠加，提前续只会浪费）；手动运行工作流默认强制续一次，方便测试；cron 可在 [renew.yml](.github/workflows/renew.yml) 里调整
* 脚本会回管理页核对剩余时间，真的变长才报成功，没变长会报未确认
* 续期要过赞助页 (blitz-ly) 的 20 秒等待 + Cloudflare Turnstile，所以脚本用 SeleniumBase 驱动浏览器，和 Bot-hosting 续期同款；机房 IP 太脏可能过不了盾
* 自动续期不代表可以无底线的薅羊毛，不建议多账号
* cron 运行时间不一定准确，得根据实际到期时间修改

## ⚠️ 免责声明
* 本程序仅供学习了解，非盈利目的，如转载须注明来源。
* 使用本程序必须遵守部署服务器所在地、所在国家和用户所在国家的法律法规，程序作者不对使用者任何不当行为负责。

━━━━━━━━━━━━━━━━━━━━━━

### 🤝 欢迎群友一起改

目前续期脚本在 GitHub Actions 里盾经常空白加载不出来，还没完全跑通。欢迎群友 Fork 后提交代码、发 PR，一起把脚本改好！
