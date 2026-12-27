# Process Management Guidelines

## Problem: pkill -9 Does Not Kill Background Processes

**Issue:**
When starting the application as a background job with `python seaboard_pyqt5.py 2>&1 &`, the process continues running even after executing `pkill -9 seaboard_pyqt5`.

**Root Cause:**
- Background jobs started with `&` in bash get cached by the shell job control system
- `pkill` searches by process name in the process table, which can be unreliable with background jobs
- The pattern matching may fail to find the process due to how bash tracks background tasks

## Solutions (In Order of Preference)

### 1. **Use kill with specific PID (BEST)**
```bash
# Get the PID from ps output
ps aux | grep seaboard_pyqt5 | grep -v grep

# Kill with exact PID
kill -9 <PID>

# Verify it's dead
ps aux | grep <PID> | grep -v grep || echo "✓ Process killed"
```

**Why it works:** Directly targets the exact process without pattern matching.

### 2. **Use killall for all matching processes**
```bash
killall -9 python
```

**Warning:** This kills ALL Python processes on the system - only use if you're sure no other Python apps should stay running.

### 3. **Use job control (if started in current shell)**
```bash
# List background jobs
jobs

# Kill by job ID (if shown as [1])
kill %1

# Or force kill
kill -9 %1
```

**When to use:** Only if the process was started in the current shell session and is tracked by bash job control.

## Recommended Pattern for Testing

```bash
# Start app in background and capture PID
cd /home/akoel/Projects/boat/general/Code/Seaboard/app && python seaboard_pyqt5.py 2>&1 &
APP_PID=$!
sleep 7

# Verify it's running
ps aux | grep $APP_PID | grep -v grep

# When done: Kill by specific PID
kill -9 $APP_PID && sleep 1
ps aux | grep $APP_PID | grep -v grep || echo "✓ App killed"
```

## Why This Matters for This Project

The seaBoard application needs to be tested after every tab extraction to ensure it still runs. Failing to properly kill test processes:
- Leaves zombie processes consuming resources
- Can cause port conflicts if the app binds to a port
- May cause confusion about whether the latest code actually works
- Interferes with subsequent test runs

## Testing Workflow

```bash
# 1. Start app
cd app && python seaboard_pyqt5.py 2>&1 &
APP_PID=$!
sleep 7

# 2. Verify running
ps aux | grep $APP_PID | grep -v grep

# 3. When done: Kill properly
kill -9 $APP_PID
sleep 1
ps aux | grep $APP_PID | grep -v grep || echo "✓ Killed"

# 4. Proceed with next task
```

## Permanent Reference
- **File:** `/home/akoel/Projects/boat/general/Code/Seaboard/.kiro/process-management.md`
- **Issue Date:** 2024-12-27
- **Context:** Tab extraction testing phase

---

# Raspberry Pi Connection & Deployment

## Testing on RP via SeaBoard Icon

**CRITICAL: When testing the app on RP after code changes, MUST run through the SeaBoard icon, not SSH terminal**

### Why Test Through the Icon?
- Icon runs via desktop shell (`bash /home/pi/Projects/seaboard/seaboard_pyqt5.sh`)
- This sets the correct working directory and environment for the GUI
- SSH terminal testing doesn't catch working directory issues
- SSH terminal doesn't catch display/Qt plugin path issues
- Real-world usage goes through the icon, so testing must too

### How to Test Through SeaBoard Icon

1. **SSH to RP and pull latest changes:**
   ```bash
   ssh pi@192.168.0.210
   cd /home/pi/Projects/seaboard
   git pull origin master
   ```

2. **Close any running SeaBoard instance:**
   ```bash
   # From RP terminal or SSH
   killall -9 python3  # Only if no other Python apps should stay running
   # OR use specific PID if other Python processes running
   ps aux | grep seaboard_pyqt5 | grep -v grep
   kill -9 <PID>
   ```

3. **Click the SeaBoard icon on RP desktop**
   - Should appear in taskbar or on desktop
   - Wait 5-8 seconds for app to start
   - Verify app window appears without errors

4. **Check for resource file errors**
   - Look for "Error: MBTiles file not found!" in app
   - Look for "Error loading water droplet marker" messages
   - Verify map displays correctly with GPS marker

5. **If app doesn't start:**
   - SSH back and check `/home/pi/.local/share/applications/Seaboard` desktop file
   - Verify `seaboard_pyqt5.sh` has correct `cd` command (should NOT be commented out)
   - Run shell script manually: `bash /home/pi/Projects/seaboard/seaboard_pyqt5.sh`
   - Check for file path errors in output

### Shell Script Requirements

The `seaboard_pyqt5.sh` script **MUST** have these critical lines uncommented:

```bash
SEABOARD_DIR="/home/pi/Projects/seaboard"
cd "$SEABOARD_DIR" || exit 1
```

**❌ DO NOT HAVE COMMENTED OUT:**
```bash
#SEABOARD_DIR="/home/pi/Projects/seaboard"
#cd "$SEABOARD_DIR" || exit 1
```

If commented out, the app starts from wrong directory and fails to find resources.

## RP SSH Configuration

**CORRECT RP IP:** `192.168.0.210`
**SSH User:** `pi`
**SSH Config Alias:** `rpi` (in ~/.ssh/config)

### SSH Connection
```bash
# Method 1: Direct IP
ssh pi@192.168.0.210

# Method 2: Using alias (after updating ~/.ssh/config with correct IP)
ssh rpi
```

### RP Seaboard Location
```
Path: /home/pi/Projects/seaboard
```

### Pull Latest Changes
```bash
ssh pi@192.168.0.210 "cd /home/pi/Projects/seaboard && git pull origin master"
```

## Important Notes

**❌ DO NOT USE:**
- `192.168.0.207` - This is a stale/outdated IP address in the SSH config
- `~/seaboard` - RP uses `/home/pi/Projects/seaboard`

**✅ ALWAYS USE:**
- `192.168.0.210` - The correct, current IP for the Raspberry Pi
- `/home/pi/Projects/seaboard` - The actual location of the project on RP

## Why This Matters

The SSH config file had outdated information. Always verify IP addresses with the actual user/team before attempting connections. Using wrong IPs wastes time and causes confusion.
