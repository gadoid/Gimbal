# restart-services.ps1 — 三服务脱离会话外壳启动(2026-09-28)
# 背景:run_in_background 的 bash 外壳被回收时会带走整个进程树(启动
# 正常、探针绿、随后无痕消失,外壳报 exit 127)。Start-Process 让进程
# 挂在自己的树里,与会话 shell 解耦;输出重定向到各目录日志文件。
# 解释器钉项目 venv(2026-10-13):裸 'python' 在 PowerShell 里解析到
# PATH 首位的 miniconda,缺 loguru 等平台依赖,后端起不来且无日志
# (Start-Process 静默失败)——两服务统一显式路径,不再依赖 PATH 顺序。
$ErrorActionPreference = 'Continue'
$py = 'D:\Gimbal\Scripts\python.exe'

# plate 构件根(版本模型 3.6/B2 唯一来源):plate/artifacts 分支的检出,
# 发版/按修订读取/冷化都从这里取;子进程继承本变量(2026-10-12 W14)。
$env:PLATE_ARTIFACTS_PATH = 'D:\Gimbal\plate-artifacts'

# plate 端口(2026-11-10):8765 落进 Hyper-V 动态排除段 8690-8789(bind
# 10013),钉 8890(排除段外);后端 .env 的 PLATE_BASE_URL 同步指这里。
# 2026-12-17:排除段每次开机重排,8890 落进当次的 8873-8972(同样 10013)。
# 本机动态端口段是 1024-15000,段内没有一直安全的端口,改钉段外的 18890;
# 前端 vite.config.ts 的 /plate 代理目标同步指这里。
$env:PLATE_PORT = '18890'

Start-Process -FilePath $py -ArgumentList 'run_plate.py' `
  -WorkingDirectory 'D:\Gimbal\Gimbal\src\gimbal-plate' -WindowStyle Hidden `
  -RedirectStandardOutput 'D:\Gimbal\Gimbal\src\gimbal-plate\plate-out.log' `
  -RedirectStandardError  'D:\Gimbal\Gimbal\src\gimbal-plate\plate-err.log'

Start-Process -FilePath $py `
  -ArgumentList '-m','uvicorn','app.main:app','--host','0.0.0.0','--port','8000' `
  -WorkingDirectory 'D:\Gimbal\Gimbal\src\gimbal-platform\backend' -WindowStyle Hidden `
  -RedirectStandardOutput 'D:\Gimbal\Gimbal\src\gimbal-platform\backend\interaction-rollout.log' `
  -RedirectStandardError  'D:\Gimbal\Gimbal\src\gimbal-platform\backend\interaction-rollout.err.log'

Start-Process -FilePath 'cmd' -ArgumentList '/c','npm','run','dev' `
  -WorkingDirectory 'D:\Gimbal\Gimbal\src\gimbal-platform\frontend' -WindowStyle Hidden `
  -RedirectStandardOutput 'D:\Gimbal\Gimbal\src\gimbal-platform\frontend\vite-out.log' `
  -RedirectStandardError  'D:\Gimbal\Gimbal\src\gimbal-platform\frontend\vite-err.log'
