import colorama

print("--- Running Colorama Diagnostic Test ---")
print("This test will help diagnose color support in your specific terminal environment.")

# Test 1: No colorama initialization. Sends raw ANSI codes directly.
# This is our baseline to see if the terminal handles ANSI natively.
print("\nTest 1 (Raw ANSI): \033[91mThis text should be RED.\033[0m")

# Test 2: Initialize with wrap=False. This is the recommended mode for
# POSIX-like terminals on Windows (like Git Bash or Cygwin).
colorama.init(wrap=False)
print("Test 2 (wrap=False): \033[93mThis text should be YELLOW.\033[0m")
colorama.deinit()

# Test 3: Default initialization. This is for native Windows consoles
# (cmd.exe, PowerShell) and is expected to fail in Cygwin.
colorama.init() # This is wrap=True by default
print("Test 3 (Default Init): \033[92mThis text should be GREEN.\033[0m")
colorama.deinit()

print("\n--- Test Complete ---")

