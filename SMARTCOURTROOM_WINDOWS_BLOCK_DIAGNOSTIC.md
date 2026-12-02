# SMARTCOURTROOM WINDOWS APPLICATION CONTROL DIAGNOSTIC REPORT

## Environment
- **Python version:** `3.11.9 (tags/v3.11.9:de54cf5, Apr 2 2024, 10:12:12) [MSC v.1938 64 bit (AMD64)]`
- **Python executable:** `C:\Users\acer\AppData\Local\Programs\Python\Python311\python.exe`
- **Virtual environment:** `None` active (`VIRTUAL_ENV` unset); `.venv-eval\Scripts\python.exe` exists (`Python 3.11.9`, `pip 24.0`)
- **pip executable:** `C:\Users\acer\AppData\Local\Programs\Python\Python311\Scripts\pip.exe` (blocked); `python -m pip` (`pip 26.3`) works
- **Architecture:** `64 bit` (`AMD64`)

## Package Status

| Package | Version | Location | Import |
|---|---|---|---|
| `torch` | `2.15.0+cpu` | `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages` | **PASS** |
| `regex` | `2026.11.19` | `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages` | **FAIL** |
| `transformers` | `5.23.0` | `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages` | **FAIL** |
| `sentence-transformers` | `6.3.0` | `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages` | **FAIL** |
| `faiss` (`faiss-cpu`) | `1.16.0` | `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages` | **PASS** |

## Blocked Components

1. **File:** `_regex.cp311-win_amd64.pyd` (736,256 bytes)
   - **Path:** `C:\Users\acer\AppData\Local\Programs\Python\Python311\Lib\site-packages\regex\_regex.cp311-win_amd64.pyd`
   - **Triggered by:** `import regex` (transitively by `transformers` and `sentence_transformers`)
   - **Windows error:** `ImportError: DLL load failed while importing _regex: An Application Control policy has blocked this file.`
   - **Digital signature:** `NotSigned` (`Get-AuthenticodeSignature`)
   - **Relevant Event ID:** `UnauthorizedAccessException` when reading `Microsoft-Windows-CodeIntegrity/Operational` as standard user
   - **Probable reason:** Windows Application Control / Device Guard blocks unsigned native `.pyd` binaries.

2. **File:** `pip.exe`
   - **Path:** `C:\Users\acer\AppData\Local\Programs\Python\Python311\Scripts\pip.exe`
   - **Triggered by:** `pip --version`
   - **Windows error:** `Program 'pip.exe' failed to run: An Application Control policy has blocked this file`
   - **Digital signature:** `NotSigned` (`Get-AuthenticodeSignature`)
   - **Technical note:** `python -m pip` succeeds because it invokes `pip` as a Python module inside the allowed `python.exe` interpreter rather than launching the unsigned `pip.exe` wrapper.

## Dependency Chain
```text
SmartCourtroom
  -> sentence-transformers (6.3.0)
    -> transformers (5.23.0)
      -> regex (2026.11.19)
        -> _regex.cp311-win_amd64.pyd (NotSigned)
          -> BLOCKED BY WINDOWS APPLICATION CONTROL
```

## Root Cause
- **CONFIRMED:** Windows Application Control / Device Guard policy blocking unsigned native executables/DLLs (`_regex.cp311-win_amd64.pyd` and `pip.exe`).
- **CONFIRMED:** `torch` and `faiss-cpu` are **not** blocked and import cleanly.
- **CONFIRMED:** `.venv-eval` exists and `.venv-eval\Scripts\python.exe -m pip` works, though previous commands ran against global Python.

## Safe Solutions (Ranked)
1. **Google Colab / Linux evaluation environment:** Run the already-pushed 50-judgment benchmark in Colab/Linux where Windows Application Control does not apply.
2. **WSL2 (Ubuntu) / Docker Linux container:** Run `Dockerfile` or WSL2 on this machine if enabled by policy.
3. **Administrator-approved / signed package policy:** Contact the system/IT administrator if local Windows execution of `regex` / `transformers` is required.
