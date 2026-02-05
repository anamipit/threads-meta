#!/usr/bin/env python3
"""
Threads (Meta) Client using cookie-based authentication.
Supports posting, replying, and fetching notifications.
"""

import json
import os
import sys
import asyncio
import re
import time
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import quote

try:
    import httpx
except ImportError:
    print("ERROR: httpx library required. Run: pip install httpx")
    sys.exit(1)

# Threads character limit
THREADS_CHAR_LIMIT = 500

# Default cookie location
DEFAULT_COOKIES_PATH = Path.home() / ".openclaw" / "threads_cookies.json"

# Replied tracking file
REPLIED_POSTS_FILE = Path.home() / ".openclaw" / "threads_replied.json"

# API endpoints
THREADS_API_URL = "https://www.threads.net/api/graphql"
INSTAGRAM_API_URL = "https://i.instagram.com/api/v1"


class ThreadsClient:
    """Threads client using cookie authentication."""
    
    # Replied posts tracking
    @staticmethod
    def load_replied_posts(path: Path = REPLIED_POSTS_FILE) -> set:
        """Load set of already-replied post IDs."""
        if path.exists():
            with open(path, 'r') as f:
                data = json.load(f)
                return set(data.get("replied_ids", []))
        return set()
    
    @staticmethod
    def save_replied_posts(replied_ids: set, path: Path = REPLIED_POSTS_FILE):
        """Save set of replied post IDs."""
        from datetime import datetime
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w') as f:
            json.dump({
                "replied_ids": list(replied_ids),
                "last_updated": datetime.now().isoformat()
            }, f, indent=2)
    
    def __init__(self, cookies_path: Optional[str] = None):
        """
        Initialize Threads client.
        
        Args:
            cookies_path: Path to JSON file containing cookies
        """
        cookies_file = Path(cookies_path) if cookies_path else DEFAULT_COOKIES_PATH
        
        if not cookies_file.exists():
            raise ValueError(f"Cookies file not found: {cookies_file}")
        
        with open(cookies_file, 'r') as f:
            cookies = json.load(f)
        
        # Handle both formats
        if isinstance(cookies, list):
            self.cookies = {c.get("name", c.get("Name")): c.get("value", c.get("Value")) for c in cookies}
        else:
            self.cookies = cookies
        
        # Build headers
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Origin": "https://www.threads.net",
            "Referer": "https://www.threads.net/",
            "X-IG-App-ID": "238260118697367",  # Threads web app ID
            "X-ASBD-ID": "129477",
            "X-IG-WWW-Claim": "0",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
        }
        
        # Set CSRF token if available
        if "csrftoken" in self.cookies:
            self.headers["X-CSRFToken"] = self.cookies["csrftoken"]
        
        self.user_id = None
        self.username = None
        
        # Extract user ID from ds_user_id cookie if present
        if "ds_user_id" in self.cookies:
            self.user_id = self.cookies["ds_user_id"]
    
    def _get_client(self) -> httpx.AsyncClient:
        """Get configured httpx client."""
        return httpx.AsyncClient(
            headers=self.headers,
            cookies=self.cookies,
            timeout=30.0,
            follow_redirects=True
        )
    
    async def verify(self) -> dict:
        """Verify authentication and get user info."""
        async with self._get_client() as client:
            try:
                # Try to get current user info via Instagram API
                url = f"{INSTAGRAM_API_URL}/users/{self.user_id}/info/"
                
                resp = await client.get(url)
                
                if resp.status_code == 200:
                    data = resp.json()
                    user = data.get("user", {})
                    self.username = user.get("username")
                    return {
                        "authenticated": True,
                        "user_id": self.user_id,
                        "username": self.username,
                        "name": user.get("full_name")
                    }
                
                # Fallback: try Threads GraphQL
                return await self._verify_via_graphql(client)
                
            except Exception as e:
                return {
                    "authenticated": False,
                    "error": str(e)
                }
    
    async def _verify_via_graphql(self, client: httpx.AsyncClient) -> dict:
        """Verify via Threads GraphQL API."""
        try:
            # GraphQL query for current user
            doc_id = "23996318473300828"  # UserProfileQuery
            
            if not self.user_id:
                return {"authenticated": False, "error": "No user ID found in cookies (ds_user_id)"}
            
            variables = {"userID": self.user_id}
            
            data = {
                "doc_id": doc_id,
                "variables": json.dumps(variables)
            }
            
            resp = await client.post(THREADS_API_URL, data=data)
            
            if resp.status_code == 200:
                result = resp.json()
                user_data = result.get("data", {}).get("userData", {}).get("user", {})
                self.username = user_data.get("username")
                return {
                    "authenticated": True,
                    "user_id": self.user_id,
                    "username": self.username,
                    "name": user_data.get("full_name")
                }
            
            return {"authenticated": False, "error": f"HTTP {resp.status_code}"}
        except Exception as e:
            return {"authenticated": False, "error": str(e)}
    
    async def post(self, text: str, reply_to_id: Optional[str] = None) -> dict:
        """
        Post to Threads. Auto-splits into thread if > 500 chars.
        
        Args:
            text: Post text
            reply_to_id: Post ID to reply to (optional)
        
        Returns:
            dict with post data
        """
        posts = self._split_into_thread(text)
        results = []
        current_reply_to = reply_to_id
        
        async with self._get_client() as client:
            for i, post_text in enumerate(posts):
                try:
                    result = await self._create_post(client, post_text, current_reply_to)
                    results.append({
                        "post_id": result.get("id"),
                        "text": post_text,
                        "url": f"https://www.threads.net/t/{result.get('id')}" if result.get('id') else None,
                        "index": i + 1
                    })
                    current_reply_to = result.get("id")
                except Exception as e:
                    results.append({
                        "error": str(e),
                        "text": post_text,
                        "index": i + 1
                    })
                    break
        
        return {
            "thread": len(posts) > 1,
            "total_posts": len(posts),
            "posts": results
        }
    
    async def _create_post(self, client: httpx.AsyncClient, text: str, reply_to_id: Optional[str] = None) -> dict:
        """Create a single post."""
        # Use Instagram's text post API (Threads shares infrastructure)
        url = f"{INSTAGRAM_API_URL}/media/configure_text_only_post/"
        
        # Generate upload ID
        upload_id = str(int(time.time() * 1000))
        
        payload = {
            "publish_mode": "text_post",
            "text_post_app_info": json.dumps({"reply_control": 0}),
            "timezone_offset": "0",
            "source_type": "4",
            "_uid": self.user_id,
            "device_id": f"android-{uuid.uuid4().hex[:16]}",
            "caption": text,
            "upload_id": upload_id,
            "device": json.dumps({
                "manufacturer": "OnePlus",
                "model": "ONEPLUS+A3003",
                "android_version": 26,
                "android_release": "8.0.0"
            })
        }
        
        if reply_to_id:
            payload["replied_to_id"] = reply_to_id
        
        headers = {**self.headers}
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        
        resp = await client.post(url, data=payload, headers=headers)
        
        if resp.status_code == 200:
            data = resp.json()
            if data.get("status") == "ok":
                media = data.get("media", {})
                return {
                    "id": media.get("id") or media.get("pk"),
                    "code": media.get("code")
                }
        
        # If Instagram API fails, try Threads GraphQL
        return await self._create_post_graphql(client, text, reply_to_id)
    
    async def _create_post_graphql(self, client: httpx.AsyncClient, text: str, reply_to_id: Optional[str] = None) -> dict:
        """Create post via Threads GraphQL API."""
        doc_id = "25206440146255911"  # CreateTextPostMutation
        
        variables = {
            "text": text,
            "publish_mode": "text_post",
            "reply_control": 0
        }
        
        if reply_to_id:
            variables["reply_to_id"] = reply_to_id
        
        data = {
            "doc_id": doc_id,
            "variables": json.dumps(variables)
        }
        
        resp = await client.post(THREADS_API_URL, data=data)
        
        if resp.status_code == 200:
            result = resp.json()
            post_data = result.get("data", {}).get("createTextPost", {})
            return {
                "id": post_data.get("id"),
                "code": post_data.get("code")
            }
        
        raise Exception(f"Failed to create post: HTTP {resp.status_code}")
    
    def _split_into_thread(self, text: str, signature: str = "") -> list[str]:
        """Split long text into multiple posts."""
        effective_limit = THREADS_CHAR_LIMIT - len(signature) - 10  # Reserve for (n/m)
        
        if len(text) + len(signature) <= THREADS_CHAR_LIMIT:
            return [text + signature if signature else text]
        
        posts = []
        remaining = text.strip()
        
        while remaining:
            if len(remaining) <= effective_limit:
                posts.append(remaining)
                break
            
            chunk = remaining[:effective_limit]
            break_point = effective_limit
            
            # Try sentence endings
            for punct in ['. ', '! ', '? ', '\n\n', '\n']:
                idx = chunk.rfind(punct)
                if idx > effective_limit * 0.4:
                    break_point = idx + len(punct)
                    break
            else:
                space_idx = chunk.rfind(' ')
                if space_idx > effective_limit * 0.3:
                    break_point = space_idx + 1
            
            posts.append(remaining[:break_point].rstrip())
            remaining = remaining[break_point:].lstrip()
        
        if len(posts) > 1:
            total = len(posts)
            posts = [f"{post} ({i+1}/{total})" for i, post in enumerate(posts)]
        
        if signature and posts:
            posts[-1] = posts[-1] + signature
        
        return posts
    
    async def get_notifications(self, count: int = 20) -> list[dict]:
        """Get recent notifications/mentions."""
        async with self._get_client() as client:
            try:
                # Use Instagram notifications endpoint
                url = f"{INSTAGRAM_API_URL}/news/inbox/"
                
                resp = await client.get(url)
                
                if resp.status_code == 200:
                    data = resp.json()
                    stories = data.get("new_stories", []) + data.get("old_stories", [])
                    
                    notifications = []
                    for story in stories[:count]:
                        if story.get("type") == 1:  # Mention/comment type
                            notifications.append({
                                "id": story.get("pk"),
                                "text": story.get("args", {}).get("text", ""),
                                "user_id": str(story.get("args", {}).get("profile_id", "")),
                                "username": story.get("args", {}).get("profile_name", ""),
                                "timestamp": story.get("args", {}).get("timestamp", "")
                            })
                    
                    return notifications
                
                return [{"error": f"HTTP {resp.status_code}"}]
                
            except Exception as e:
                return [{"error": str(e)}]
    
    async def reply(self, post_id: str, text: str, signature: str = "[AI Nam]", track: bool = True) -> dict:
        """Reply to a post with signature and track to avoid double-reply."""
        full_text = f"{text}\n\n{signature}" if signature else text
        result = await self.post(full_text, reply_to_id=post_id)
        
        # Track replied post
        if track and result.get("posts"):
            replied = self.load_replied_posts()
            replied.add(str(post_id))
            self.save_replied_posts(replied)
        
        return result


def run_async(coro):
    """Run async function."""
    return asyncio.run(coro)


def main():
    """CLI interface."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Threads (Meta) CLI Client")
    parser.add_argument("--cookies", "-c", help="Path to cookies JSON file")
    
    subparsers = parser.add_subparsers(dest="command", help="Command to run")
    
    # Verify
    subparsers.add_parser("verify", help="Verify authentication")
    
    # Post
    post_parser = subparsers.add_parser("post", help="Create a post")
    post_parser.add_argument("text", help="Post text")
    post_parser.add_argument("--reply-to", "-r", help="Post ID to reply to")
    
    # Notifications
    notif_parser = subparsers.add_parser("notifications", help="Get notifications")
    notif_parser.add_argument("--count", "-n", type=int, default=20, help="Number to fetch")
    notif_parser.add_argument("--show-all", action="store_true", help="Show all, not just new")
    
    # Reply
    reply_parser = subparsers.add_parser("reply", help="Reply to a post")
    reply_parser.add_argument("post_id", help="Post ID to reply to")
    reply_parser.add_argument("text", help="Reply text")
    reply_parser.add_argument("--signature", "-s", default="[AI Nam]", help="Signature to append")
    
    # Mark as replied (without actually replying)
    mark_parser = subparsers.add_parser("mark", help="Mark post as replied")
    mark_parser.add_argument("post_id", help="Post ID to mark")
    
    # List replied
    subparsers.add_parser("replied", help="Show replied post IDs")
    
    # Clear replied history
    subparsers.add_parser("clear", help="Clear replied history")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    try:
        client = ThreadsClient(cookies_path=args.cookies)
        
        if args.command == "verify":
            result = run_async(client.verify())
            if result.get("authenticated"):
                print(f"✓ Authenticated as @{result['username']} (ID: {result['user_id']})")
            else:
                print(f"✗ Authentication failed: {result.get('error')}")
            print(json.dumps(result, indent=2))
        
        elif args.command == "post":
            result = run_async(client.post(args.text, reply_to_id=getattr(args, 'reply_to', None)))
            print(json.dumps(result, indent=2))
        
        elif args.command == "notifications":
            notifs = run_async(client.get_notifications(count=args.count))
            replied = ThreadsClient.load_replied_posts()
            
            new_notifs = []
            for n in notifs:
                if n.get("id") and str(n["id"]) not in replied:
                    new_notifs.append(n)
            
            if args.show_all:
                print(f"All notifications ({len(notifs)}):")
                for n in notifs:
                    status = "✓ replied" if str(n.get("id", "")) in replied else "⏳ new"
                    print(f"[{status}] ID:{n.get('id')} @{n.get('username')}: {n.get('text')}")
            else:
                print(f"New notifications ({len(new_notifs)}):")
                for n in new_notifs:
                    print(f"ID:{n.get('id')} @{n.get('username')}: {n.get('text')}")
            
            print("\n--- JSON Output ---")
            print(json.dumps(new_notifs if not args.show_all else notifs, indent=2))
        
        elif args.command == "reply":
            result = run_async(client.reply(args.post_id, args.text, signature=args.signature))
            print(json.dumps(result, indent=2))
        
        elif args.command == "mark":
            replied = ThreadsClient.load_replied_posts()
            replied.add(args.post_id)
            ThreadsClient.save_replied_posts(replied)
            print(f"Marked {args.post_id} as replied")
        
        elif args.command == "replied":
            replied = ThreadsClient.load_replied_posts()
            print(f"Replied posts ({len(replied)}):")
            for pid in replied:
                print(f"  - {pid}")
        
        elif args.command == "clear":
            ThreadsClient.save_replied_posts(set())
            print("Cleared replied history")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
