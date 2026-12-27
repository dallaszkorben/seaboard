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
