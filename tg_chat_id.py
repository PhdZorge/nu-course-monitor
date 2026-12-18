#!/usr/bin/env python3
"""Usage: python3 tg_chat_id.py <BOT_TOKEN>  (send any message to your bot first)"""
import json, sys, urllib.request
d = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{sys.argv[1]}/getUpdates"))
ids = {u["message"]["chat"]["id"] for u in d.get("result", []) if "message" in u}
print("\n".join(map(str, ids)) or "Нет сообщений: напишите боту /start и запустите снова")
