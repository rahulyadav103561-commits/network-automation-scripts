from netmiko import ConnectHandler
from datetime import datetime
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# =========================
# SAFE THREAD LIMIT
# =========================
MAX_THREADS = 5  # safe for production

# =========================
# CREDENTIALS
# =========================
USERNAME = Your Username
PASSWORD = Your Password
ENABLE_SECRET = r"Novell@2021"

# =========================
# FILES
# =========================
IP_FILE = "IP_List.txt"
OUTPUT_DIR = "output_Logs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# =========================
# READ IPs
# =========================
with open(IP_FILE) as f:
    routers = [ip.strip() for ip in f if ip.strip()]

# =========================
# CONNECT FUNCTION (SSH → TELNET)
# =========================
def connect_device(ip):
    ssh = {
        "device_type": "cisco_ios",
        "host": ip,
        "username": USERNAME,
        "password": PASSWORD,
        "secret": ENABLE_SECRET,
        "fast_cli": False,
        "global_delay_factor": 3,
        "timeout": 30,
    }

    telnet = {
        "device_type": "cisco_ios_telnet",
        "host": ip,
        "username": USERNAME,
        "password": PASSWORD,
        "secret": ENABLE_SECRET,
        "fast_cli": False,
        "global_delay_factor": 5,
        "timeout": 40,
    }

    try:
        return ConnectHandler(**ssh), "SSH"
    except:
        return ConnectHandler(**telnet), "TELNET"

# =========================
# SAFE RUNNING-CONFIG
# =========================
def get_running_config(ip, conn, retries=3):
    for attempt in range(1, retries + 1):
        try:
            conn.send_command_timing("terminal length 0")
            output = conn.send_command_expect(
                "show running-config",
                delay_factor=8,
                strip_prompt=False,
                strip_command=False
            )
            if output and len(output) > 200:
                return output
        except:
            pass

        try:
            conn.disconnect()
        except:
            pass

        conn, _ = connect_device(ip)
        conn.send_command_timing("enable")
        conn.send_command_timing(ENABLE_SECRET)
        time.sleep(2)

    return "ERROR: show running-config failed after retries"

# =========================
# PROCESS SINGLE ROUTER
# =========================
def process_router(ip):
    try:
        conn, mode = connect_device(ip)

        conn.send_command_timing("enable")
        conn.send_command_timing(ENABLE_SECRET)
        conn.send_command_timing("terminal length 0")
        conn.send_command_timing("terminal width 512")

        hostname = conn.find_prompt().replace("#", "").replace(">", "")
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

        commands = [
            "show clock",
            "show version",
            "show environment",
            "show power",
            "show module",
            "show inventory",
            "show redundancy",
            "show disk0",
            "show sup-bootdisk:",
            "show slavesup-bootdisk:",
            "show slavedisk0:",
            "show interfaces description",
            "show ip interface brief",
            "show logging",
        ]

        output = f"### CONNECTION MODE : {mode} ###\n"

        for cmd in commands:
            output += f"\n\n===== {cmd} =====\n"
            output += conn.send_command_timing(
                cmd,
                delay_factor=4,
                strip_prompt=False,
                strip_command=False
            )

        output += "\n\n===== show running-config =====\n"
        output += get_running_config(ip, conn)

        file_path = f"{OUTPUT_DIR}/{hostname}_{ip}_{timestamp}.txt"
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(output)

        conn.disconnect()
        print(f"[SUCCESS] {ip}")
        return ip, True

    except Exception as e:
        print(f"[FAILED] {ip} | {e}")
        return ip, False

# =========================
# MULTITHREADED EXECUTION
# =========================
success = []
failed = []

print("\n=== RUNNING SCRIPT (SAFE MODE) ===\n")

with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
    futures = [executor.submit(process_router, ip) for ip in routers]

    for future in as_completed(futures):
        ip, result = future.result()
        if result:
            success.append(ip)
        else:
            failed.append(ip)

# =========================
# RETRY FAILED ROUTERS (ONCE)
# =========================
if failed:
    print("\n=== RETRYING FAILED ROUTERS ===\n")
    retry = failed.copy()
    failed = []

    with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
        futures = [executor.submit(process_router, ip) for ip in retry]

        for future in as_completed(futures):
            ip, result = future.result()
            if result:
                success.append(ip)
            else:
                failed.append(ip)

# =========================
# FINAL SUMMARY
# =========================
print("\n========== FINAL SUMMARY ==========")
print(f"Total Routers : {len(routers)}")
print(f"Success       : {len(success)}")
print(f"Failed        : {len(failed)}")

if failed:
    print("Failed Routers:")
    for ip in failed:
        print(f" - {ip}")