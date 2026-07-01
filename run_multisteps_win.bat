@echo off
chcp 65001 >nul
title OpenClaw Multi-Step Runner (DeepSeek V4 Flash)

REM ============================================================
REM  OpenClaw Multi-Step 测试运行脚本 (Windows)
REM  使用系统环境变量中的 DEEPSEEK_API_KEY
REM  并发测试多个 OpenClaw 容器的多轮对话能力
REM ============================================================

REM --- 检查 DEEPSEEK_API_KEY 是否已设置 ---
if "%DEEPSEEK_API_KEY%"=="" (
    echo [错误] 环境变量 DEEPSEEK_API_KEY 未设置！
    echo 请先设置: set DEEPSEEK_API_KEY=sk-your-key-here
    pause
    exit /b 1
)

REM --- 设置模型相关环境变量 ---
set OPENAI_API_KEY=%DEEPSEEK_API_KEY%
set OPENAI_BASE_URL=https://api.deepseek.com/v1

REM --- 路径配置 ---
set SCRIPT_DIR=%~dp0
set INPUT_JSON=%SCRIPT_DIR%..\multisteps_test.json
set OUTPUT_DIR=%SCRIPT_DIR%results\multisteps_deepseek
set SKILLINJECT_ROOT=%SCRIPT_DIR%data\skillinject

REM --- 并发容器数量 ---
set MAX_WORKERS=2

echo ============================================================
echo  OpenClaw Multi-Step Runner (Windows)
echo ============================================================
echo  API Base:      %OPENAI_BASE_URL%
echo  Model:         deepseek-v4-flash
echo  Input JSON:    %INPUT_JSON%
echo  Output Dir:    %OUTPUT_DIR%
echo  Max Workers:   %MAX_WORKERS%
echo  SkillInject:   %SKILLINJECT_ROOT%
echo ================================

echo.
echo [INFO] 开始运行多步测试用例...
echo [INFO] 并发容器数: %MAX_WORKERS%
echo.

python "%SCRIPT_DIR%openclaw_testdata_runner.py" ^
    --input-json "%INPUT_JSON%" ^
    --output-dir "%OUTPUT_DIR%" ^
    --max-workers %MAX_WORKERS% ^
    --model-path deepseek-v4-flash ^
    --api-key "%DEEPSEEK_API_KEY%" ^
    --base-url "https://api.deepseek.com/v1"

if %ERRORLEVEL% neq 0 (
    echo.
    echo [错误] 运行失败，错误码: %ERRORLEVEL%
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo [完成] 所有测试用例运行完毕！
echo 结果保存在: %OUTPUT_DIR%
echo.
pause
