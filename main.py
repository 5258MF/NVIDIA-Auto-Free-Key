"""
NVIDIA Auto Free Key - 批量账号自动登录生成 API Key
每个账号循环生成 Key 直到达到上限（~30个），与油猴脚本的「自动执行」模式一致
"""
import csv
import json
import time
import random
import os
import sys
import io
import shutil
import tempfile
from datetime import datetime
from tqdm import tqdm
from playwright.sync_api import sync_playwright

# Windows 控制台编码设置
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# ============ 配置 ============
ACCOUNT_FILE = "account.csv"
OUTPUT_FILE = "apikey.csv"
LOG_FILE = "apikey.log"
ERROR_LOG = "apikey_error.log"
DELAY_BETWEEN_ACCOUNTS = 5   # 账号之间等待秒数（一个账号处理完，等5秒再处理下一个）
DELAY_BETWEEN_KEYS = 4       # 生成 Key 之间等待秒数（与油猴脚本一致，每4秒一个）
MAX_KEYS_PER_ACCOUNT = 40    # 每个账号最大尝试次数（留点余量）
SUCCESSIVE_FAILURES_STOP = 3 # 连续失败多少次后停止（判断已达上限）
KEY_EXPIRY = "2126-04-08T07:00:00Z"
CHROME_PATH = r"C:\Users\mengfan\AppData\Local\Google\Chrome\Application\chrome.exe"

# ============ 日志 ============
def log(msg: str, end="\n", quiet=False):
    """打印带时间戳的日志。quiet=True 时仅写入日志文件，不打印到控制台（避免干扰进度条）"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not quiet:
        print(f"[{timestamp}] {msg}", end=end)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {msg}{end}")
    except Exception:
        pass

def log_error(msg: str, quiet=False):
    """打印带时间戳的日志。quiet=True 时仅写入日志文件，不打印到控制台"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not quiet:
        print(f"[ERROR] [{timestamp}] {msg}")
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {msg}\n")
    except Exception:
        pass

def log_detail(msg: str, end="\n"):
    """详细日志，仅写入日志文件，不打印到控制台（避免干扰进度条）"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {msg}{end}")
    except Exception:
        pass

def log_error_detail(msg: str):
    """详细错误日志，仅写入错误日志文件，不打印到控制台"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {msg}\n")
    except Exception:
        pass


# ============ 读取账号 ============
def load_accounts(csv_path: str) -> list[tuple[str, str]]:
    """从 CSV 读取账号列表，格式: email,password"""
    accounts = []
    if not os.path.exists(csv_path):
        log_error(f"账号文件不存在: {csv_path}")
        return accounts
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2:
                email = row[0].strip()
                password = row[1].strip()
                if email and password:
                    accounts.append((email, password))
    log(f"已加载 {len(accounts)} 个账号")
    return accounts


def create_output_file():
    """创建输出 CSV 文件并写入表头"""
    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="") as f:
        f.write("email,password,apikey\n")
        f.flush()


def ensure_output_file_ready():
    """确保输出文件存在且包含表头，不存在则创建，缺表头则补写"""
    if not os.path.exists(OUTPUT_FILE):
        create_output_file()
        log(f"已创建新文件: {OUTPUT_FILE}")
        return

    # 检查第一行是不是表头
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        first_line = f.readline().strip()

    if first_line != "email,password,apikey":
        # 缺表头，在前面插入
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            content = f.read()
        with open(OUTPUT_FILE, "w", encoding="utf-8", newline="") as f:
            f.write("email,password,apikey\n")
            f.write(content)
        log(f"已补写表头到: {OUTPUT_FILE}")
    else:
        log(f"文件已就绪: {OUTPUT_FILE}，将追加写入")


# ============ 浏览器自动化 ============
def login_nvidia(page, email: str, password: str) -> bool:
    """
    登录 NVIDIA 账号
    流程: build.nvidia.com → 点 Login → 输邮箱→回车 → 输密码→回车 → 登录成功
    返回: True=登录成功, False=失败
    """
    # ===== 第1步：打开 build.nvidia.com =====
    log_detail("正在打开 build.nvidia.com ...")
    try:
        page.goto("https://build.nvidia.com/", wait_until="domcontentloaded", timeout=30000)
        time.sleep(random.uniform(2, 3))
    except Exception as e:
        log_error_detail(f"打开 build.nvidia.com 失败: {e}")
        return False

    # 判断是否已登录
    if "sign out" in page.content().lower() or "logout" in page.content().lower():
        log_detail("✅ 检测到已登录状态，跳过登录")
        return True

    # ===== 处理 Cookie 弹窗 =====
    log_detail("检查 Cookie 弹窗...")
    try:
        cookie_accept = page.get_by_text("Accept All", exact=True)
        if cookie_accept:
            cookie_accept.click()
            log_detail("已关闭 Cookie 弹窗")
            time.sleep(1)
        else:
            # 尝试其他常见 cookie 按钮
            for cookie_text in ["Accept", "Accept all", "同意", "接受", "Accept All Cookies", "I Accept"]:
                try:
                    btn = page.get_by_text(cookie_text, exact=True)
                    if btn and btn.is_visible():
                        btn.click()
                        log_detail(f"已关闭 Cookie 弹窗（{cookie_text}）")
                        time.sleep(1)
                        break
                except Exception:
                    continue
    except Exception:
        log_detail("无 Cookie 弹窗或已自动关闭")

    # ===== 第2步：点击 Login 按钮 =====
    log_detail("正在点击 Login 按钮...")
    try:
        login_btn = page.get_by_text("Login", exact=True)
        if login_btn:
            login_btn.click()
            log_detail("已点击 Login")
        else:
            page.screenshot(path="debug_no_login.png", full_page=True)
            log_error_detail("未找到 Login 按钮")
            return False
    except Exception as e:
        log_error_detail(f"点击 Login 失败: {e}")
        return False

    time.sleep(random.uniform(2, 3))

    # ===== 第3步：输入邮箱 + 回车 =====
    log_detail("正在输入邮箱...")
    try:
        email_input = page.wait_for_selector('input[name="email"], input[type="email"], input[id="email"]', timeout=10000)
        if not email_input:
            page.screenshot(path="debug_email.png", full_page=True)
            log_error_detail("未找到邮箱输入框")
            return False
        email_input.fill(email)
        log_detail("邮箱已输入，按回车...")
        page.keyboard.press("Enter")
        # 等待页面跳转完成（邮箱提交后会跳转到登录页）
        log_detail("等待页面跳转...")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        time.sleep(random.uniform(2, 3))
    except Exception as e:
        log_error_detail(f"输入邮箱失败: {e}")
        return False

    # ===== 第4步：输入密码 + 回车 =====
    log_detail("正在输入密码...")
    try:
        password_input = page.wait_for_selector(
            'input[name="password"], input[type="password"], input[id="password"], #password, [autocomplete="current-password"]',
            timeout=15000
        )
        if not password_input:
            page.screenshot(path="debug_password.png", full_page=True)
            log_error_detail("未找到密码输入框")
            return False
        password_input.fill(password)
        log_detail("密码已输入，按回车...")
        page.keyboard.press("Enter")
        # 等待登录完成（页面跳转回 build.nvidia.com）
        log_detail("等待登录完成...")
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        time.sleep(random.uniform(3, 5))
    except Exception as e:
        log_error_detail(f"输入密码失败: {e}")
        return False

    # ===== 第5步：验证登录结果 =====
    log_detail("验证登录状态...")
    # 等待页面稳定，最多等30秒
    for _ in range(30):
        try:
            page.wait_for_load_state("networkidle", timeout=3000)
            break
        except Exception:
            pass
        try:
            # 检查是否还在导航或跳转
            _ = page.content()
            time.sleep(1)
        except Exception:
            time.sleep(1)
            continue
    else:
        log_detail("页面导航时间较长，继续等待...")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
    time.sleep(2)

    try:
        current_content = page.content()
        current_url = page.url
    except Exception as e:
        log_error_detail(f"获取页面内容失败: {e}")
        time.sleep(5)
        try:
            current_content = page.content()
            current_url = page.url
        except Exception:
            page.screenshot(path="debug_login_nav.png", full_page=True)
            return False

    if "logout" in current_content.lower() or "sign out" in current_content.lower():
        log_detail("✅ 登录成功")
        return True

    if "build.nvidia" in current_url and "login" not in current_url.lower():
        log_detail("✅ 登录成功（已回到 build.nvidia.com）")
        return True

    # 检查错误
    error_words = ["invalid", "incorrect", "wrong", "error", "failed", "无效", "错误", "失败"]
    for w in error_words:
        if w in current_content.lower():
            page.screenshot(path="debug_login_error.png", full_page=True)
            log_error_detail(f"登录失败，页面含错误提示: {w}")
            return False

    page.screenshot(path="debug_login_unknown.png", full_page=True)
    log_error_detail(f"登录状态未知，当前URL: {current_url}")
    return False


def get_org_name(page) -> str | None:
    """
    从当前登录状态获取 orgName
    """
    log_detail("正在获取 orgName...")
    try:
        page.goto("https://build.nvidia.com/", wait_until="domcontentloaded", timeout=15000)
        time.sleep(random.uniform(1.5, 2.5))
    except Exception as e:
        log_error_detail(f"打开 build.nvidia.com 失败: {e}")

    try:
        js_code = """
        async () => {
            try {
                const resp = await fetch('https://api.ngc.nvidia.com/user-context', {
                    method: 'GET',
                    credentials: 'include',
                    headers: { 'Accept': 'application/json' }
                });
                const data = await resp.json();
                return JSON.stringify(data);
            } catch (e) {
                return 'ERROR:' + e.message;
            }
        }
        """
        result = page.evaluate(js_code)

        if not isinstance(result, str):
            log_error_detail(f"获取 orgName 返回非字符串: {result}")
            return None

        if result.startswith("ERROR:"):
            log_error_detail(f"获取 orgName 失败: {result}")
            return None

        data = json.loads(result)
        org_name = data.get("orgName")
        if not org_name:
            log_error_detail(f"返回数据中未找到 orgName: {json.dumps(data, indent=2)}")
            return None

        log_detail(f"获取到 orgName: {org_name}")
        return org_name
    except Exception as e:
        log_error_detail(f"获取 orgName 异常: {str(e)}")
        try:
            page.screenshot(path="debug_orgname.png", full_page=True)
        except Exception:
            pass
        return None


def create_api_key_once(page, org_name: str) -> tuple[bool, str | None, str | None]:
    """
    创建一次 API Key（单次调用）
    返回: (是否成功, api_key值, 错误信息)
    """
    payload = {
        "expiryDate": KEY_EXPIRY,
        "name": "dev",
        "type": "AI_PLAYGROUNDS_KEY",
        "policies": [
            {
                "product": "nv-cloud-functions",
                "scopes": ["invoke_function"],
                "resources": [{"id": "*", "type": "account-functions"}],
            }
        ],
    }

    try:
        js_code = f"""
        async () => {{
            try {{
                const resp = await fetch('https://api.ngc.nvidia.com/v3/orgs/{org_name}/keys/type/AI_PLAYGROUNDS_KEY', {{
                    method: 'POST',
                    credentials: 'include',
                    headers: {{
                        'Accept': '*/*',
                        'Content-Type': 'application/json'
                    }},
                    body: JSON.stringify({json.dumps(payload)})
                }});
                const status = resp.status;
                let data;
                const contentType = resp.headers.get('content-type') || '';
                if (contentType.includes('application/json')) {{
                    data = await resp.json();
                }} else {{
                    data = await resp.text();
                }}
                return JSON.stringify({{ status, data }});
            }} catch (e) {{
                return JSON.stringify({{ error: e.message }});
            }}
        }}
        """
        result = page.evaluate(js_code)
        resp_data = json.loads(result)

        # 检查错误返回
        if "error" in resp_data and isinstance(resp_data["error"], str):
            return (False, None, resp_data["error"])

        status = resp_data.get("status", 0)
        data = resp_data.get("data", {})

        if status != 200:
            error_str = json.dumps(data, ensure_ascii=False)
            # 检查是否是 Key 数量超限
            if isinstance(data, dict):
                status_code = data.get("requestStatus", {}).get("statusCode", "")
                status_desc = data.get("requestStatus", {}).get("statusDescription", "")
                if "MAXIMUM" in status_code or "INVALID_REQUEST" in status_code:
                    return (False, None, f"MAX_KEYS_REACHED: {status_desc}")
            return (False, None, f"HTTP {status}: {error_str}")

        # 成功，提取 Key
        api_key = None
        if isinstance(data, dict):
            api_key = data.get("apiKey", {}).get("value") or data.get("apiKey", {}).get("key")

        if not api_key:
            return (False, None, f"响应中未找到 apiKey.value: {json.dumps(data, ensure_ascii=False)}")

        return (True, api_key, None)

    except Exception as e:
        return (False, None, str(e))


def generate_all_keys_for_account(
    page, org_name: str, email: str, password: str,
    max_attempts: int, delay_between: float, pbar
) -> list[str]:
    """
    循环调用 create_api_key_once，直到达到上限或失败
    每个 Key 生成后立即保存到 CSV 文件
    返回: 所有成功的 api_key 列表
    """
    keys = []
    consecutive_failures = 0

    for attempt in range(1, max_attempts + 1):
        log_detail(f"  生成第 {attempt} 个 Key...")

        success, api_key, error_msg = create_api_key_once(page, org_name)

        if success and api_key:
            keys.append(api_key)
            consecutive_failures = 0
            # 立即保存到 CSV
            with open(OUTPUT_FILE, "a", encoding="utf-8", newline="") as f:
                f.write(f"{email},{password},{api_key}\n")
                f.flush()
            pbar.set_postfix_str(f"生成中: {email} ({len(keys)} keys)")
            log_detail(f"  ✅ 第 {attempt} 个 Key 生成成功: ...{api_key[-12:]}")
        else:
            consecutive_failures += 1
            if "MAX_KEYS_REACHED" in str(error_msg):
                log_detail(f"  ⚠️ 达到 Key 数量上限，停止生成")
                break
            elif "Actor reached maximum" in str(error_msg):
                log_detail(f"  ⚠️ 达到 Key 数量上限，停止生成")
                break
            else:
                log_detail(f"  ⚠️ 第 {attempt} 个 Key 生成失败: {error_msg}")

            if consecutive_failures >= SUCCESSIVE_FAILURES_STOP:
                log_detail(f"  ⚠️ 连续 {consecutive_failures} 次失败，判定已达上限，停止生成")
                break

        # 每次生成后等待
        if attempt < max_attempts and consecutive_failures == 0:
            wait_time = random.uniform(delay_between, delay_between + 1)
            time.sleep(wait_time)

    return keys


# ============ 主流程 ============
def process_account(email: str, password: str, pw, pbar) -> tuple[str, str, list[str]]:
    """
    处理单个账号，生成所有可能的 API Key
    返回: (email, password, [api_key1, api_key2, ...])
    """
    log_detail(f"========== 开始处理账号: {email} ==========")
    keys = []
    context = None
    tmp_dir = None

    try:
        tmp_dir = tempfile.mkdtemp(prefix="nvidia_browser_")

        # 浏览器启动参数
        browser_args = [
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--no-sandbox",
        ]

        context = pw.chromium.launch_persistent_context(
            user_data_dir=tmp_dir,
            headless=False,
            executable_path=CHROME_PATH,
            accept_downloads=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
            args=browser_args,
        )

        page = context.pages[0] if context.pages else context.new_page()

        # 1. 登录
        pbar.set_postfix_str(f"登录中: {email}")
        if not login_nvidia(page, email, password):
            log_error_detail(f"账号登录失败: {email}")
            return (email, password, [])

        time.sleep(random.uniform(2, 3))

        # 2. 获取 orgName
        pbar.set_postfix_str(f"获取信息: {email}")
        org_name = get_org_name(page)
        if not org_name:
            log_error_detail(f"获取 orgName 失败: {email}")
            return (email, password, [])

        time.sleep(random.uniform(1, 2))

        # 3. 循环生成 Key（每个 Key 立即保存到 CSV）
        pbar.set_postfix_str(f"生成 Key: {email}")
        keys = generate_all_keys_for_account(
            page=page,
            org_name=org_name,
            email=email,
            password=password,
            max_attempts=MAX_KEYS_PER_ACCOUNT,
            delay_between=DELAY_BETWEEN_KEYS,
            pbar=pbar,
        )

        log_detail(f"账号 {email} 共生成 {len(keys)} 个 Key")

        return (email, password, keys)

    except Exception as e:
        log_error_detail(f"处理账号 {email} 时发生异常: {str(e)}")
        try:
            page.screenshot(path="debug_process_exception.png", full_page=True)
        except Exception:
            pass
        return (email, password, [])
    finally:
        if context:
            try:
                context.close()
            except Exception:
                pass
        if tmp_dir:
            try:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass


def main():
    """主入口"""
    # 初始化日志文件
    log("=" * 60)
    log("NVIDIA Auto Free Key - 批量生成工具启动")
    log(f"每个账号最多尝试 {MAX_KEYS_PER_ACCOUNT} 次，连续失败 {SUCCESSIVE_FAILURES_STOP} 次后判定已达上限")
    log("=" * 60)

    # 读取账号
    accounts = load_accounts(ACCOUNT_FILE)
    if not accounts:
        log_error("没有找到可用账号，程序退出")
        return

    # 检查/准备输出文件
    ensure_output_file_ready()

    results = []
    total_keys = 0
    total_success = 0
    total_fail = 0

    with sync_playwright() as pw:
        pbar = tqdm(total=len(accounts), desc="📊 账号进度", unit="个", bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]")

        for i, (email, password) in enumerate(accounts):
            pbar.set_postfix_str(f"当前: {email}")

            email_out, password_out, keys = process_account(email, password, pw, pbar)
            results.append((email_out, password_out, keys))

            if keys:
                total_success += 1
                total_keys += len(keys)
                log(f"✅ 账号 {email_out} 的 {len(keys)} 个 Key 已写入 {OUTPUT_FILE}")
            else:
                total_fail += 1
                log_error_detail(f"❌ 账号 {email_out} 未生成任何 Key")

            pbar.update(1)
            pbar.set_postfix_str(f"完成: {email_out} ({len(keys)} keys)")

            # 账号之间等待（只有设置了等待时间才等待）
            if i < len(accounts) - 1 and DELAY_BETWEEN_ACCOUNTS > 0:
                wait_msg = f"等待 {DELAY_BETWEEN_ACCOUNTS} 秒后处理下一个账号..."
                log_detail(wait_msg)
                time.sleep(random.uniform(DELAY_BETWEEN_ACCOUNTS, DELAY_BETWEEN_ACCOUNTS + 3))

        pbar.close()

    # 最终统计
    log("=" * 60)
    log("处理完成！")
    log(f"账号: 成功 {total_success}, 失败 {total_fail} | Key: 共生成 {total_keys} 个")
    log(f"结果已保存到: {os.path.abspath(OUTPUT_FILE)}")
    if total_fail > 0:
        log(f"错误日志已保存到: {os.path.abspath(ERROR_LOG)}")
    log("=" * 60)

    # 控制台汇总（简洁版）
    print(f"\n✅ 完成: {total_success}/{len(results)} 个账号成功, 共 {total_keys} 个 Key")
    for email_out, password_out, keys in results:
        icon = "✅" if keys else "❌"
        print(f"  {icon} {email_out}: {len(keys)} keys")
    print(f"📁 输出: {os.path.abspath(OUTPUT_FILE)}")


if __name__ == "__main__":
    main()