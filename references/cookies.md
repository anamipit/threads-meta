# Cookie Setup Guide - Threads (Meta)

## Getting Threads Cookies

Threads menggunakan cookies Instagram karena sharing infrastructure dengan Meta.

### Method 1: Browser DevTools (Recommended)

1. Login ke [threads.net](https://www.threads.net)
2. Buka DevTools (F12 atau Cmd+Option+I)
3. Pergi ke **Application** tab → **Cookies** → `https://www.threads.net`
4. Export cookies berikut:
   - `sessionid` (required)
   - `csrftoken` (required - CSRF token)
   - `ds_user_id` (required - your user ID)
   - `ig_did` (optional but recommended)

### Method 2: Cookie Editor Extension

1. Install cookie editor extension (e.g., "Cookie-Editor" for Chrome/Firefox)
2. Navigate ke threads.net saat sudah login
3. Klik extension → Export as JSON
4. Simpan ke `~/.openclaw/threads_cookies.json`

## Cookie JSON Format

### Simple format (key-value):
```json
{
  "sessionid": "your_session_id_here",
  "csrftoken": "your_csrf_token_here",
  "ds_user_id": "your_user_id_here"
}
```

### Array format (dari extension export):
```json
[
  {"name": "sessionid", "value": "...", "domain": ".threads.net"},
  {"name": "csrftoken", "value": "...", "domain": ".threads.net"},
  {"name": "ds_user_id", "value": "...", "domain": ".threads.net"}
]
```

Kedua format didukung.

## Default Cookie Location

Simpan cookies di: `~/.openclaw/threads_cookies.json`

Client akan otomatis load dari lokasi ini jika tidak ada path yang dispesifikasi.

## Security Notes

⚠️ **JANGAN share cookies secara publik** - memberikan akses penuh ke akun!

- Keep `threads_cookies.json` private (chmod 600)
- Jangan commit ke version control
- Rotate dengan logout dan login ulang secara berkala
- Cookies expire saat logout atau ganti password

## Dependencies

Install required library:
```bash
pip install httpx
```

## Verifying Setup

```bash
python scripts/threads_client.py verify
```

Expected output:
```
✓ Authenticated as @username (ID: 123456789)
```
