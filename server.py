#!/usr/bin/env python3
"""
GitHub MCP Server - Поиск проектов на GitHub
Поиск репозиториев по задачам, языку, звёздам и другим параметрам
"""

import json
import sys
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timedelta


# Константы
GITHUB_API_URL = "https://api.github.com"
GITHUB_SEARCH_URL = "https://api.github.com/search"
RATE_LIMIT_DELAY = 6  # 6 секунд между запросами (10 запросов/мин без токена)
MAX_PER_PAGE = 100  # Максимум записей за запрос

# GitHub Token (опционально, увеличивает лимиты)
GITHUB_TOKEN = ""  # Вставьте токен сюда или используйте переменную окружения

_last_request_time = 0


def apply_rate_limit():
    """Rate limiting для GitHub API"""
    global _last_request_time
    current_time = time.time()
    elapsed = current_time - _last_request_time
    if elapsed < RATE_LIMIT_DELAY:
        time.sleep(RATE_LIMIT_DELAY - elapsed)
    _last_request_time = time.time()


def github_request(endpoint: str, params: dict = None) -> dict:
    """Выполняет запрос к GitHub API"""
    url = f"{GITHUB_API_URL}/{endpoint}"
    
    if params:
        url += f"?{urllib.parse.urlencode(params)}"
    
    apply_rate_limit()
    
    try:
        req = urllib.request.Request(url)
        req.add_header('Accept', 'application/vnd.github+json')
        req.add_header('User-Agent', 'GitHub-MCP-Server/1.0')
        
        if GITHUB_TOKEN:
            req.add_header('Authorization', f'Bearer {GITHUB_TOKEN}')
        
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode('utf-8'))
        
        return data
    
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8', errors='ignore')
        return {'error': f'HTTP {e.code}: {error_body[:300]}'}
    
    except Exception as e:
        return {'error': f'Request failed: {str(e)}'}


def github_search(query: str, sort: str = "stars", order: str = "desc", 
                  per_page: int = 10, page: int = 1) -> dict:
    """Поиск репозиториев через GitHub Search API"""
    
    params = {
        "q": query,
        "sort": sort,
        "order": order,
        "per_page": min(per_page, MAX_PER_PAGE),
        "page": page
    }
    
    return github_request(f"search/repositories", params)


def format_repo(repo: dict) -> str:
    """Форматирует репозиторий в читаемый текст"""
    lines = []
    
    # Название и описание
    full_name = repo.get('full_name', '')
    description = repo.get('description', 'Без описания')
    lines.append(f"**{full_name}**")
    lines.append("")
    lines.append(f"📝 {description}")
    lines.append("")
    
    # Статистика
    stars = repo.get('stargazers_count', 0)
    forks = repo.get('forks_count', 0)
    watchers = repo.get('subscribers_count', 0)
    open_issues = repo.get('open_issues_count', 0)
    
    lines.append(f"⭐ Звёзды: {stars:,}")
    lines.append(f"🍴 Форки: {forks:,}")
    lines.append(f"👁️ Наблюдатели: {watchers:,}")
    lines.append(f"📋 Issues: {open_issues}")
    
    # Язык
    language = repo.get('language', '')
    if language:
        lines.append(f"💻 Язык: {language}")
    
    # Лицензия
    license_info = repo.get('license')
    if license_info:
        license_name = license_info.get('spdx_id', '')
        if license_name and license_name != 'NOASSERTION':
            lines.append(f"📜 Лицензия: {license_name}")
    
    # Дата обновления
    updated = repo.get('updated_at', '')
    pushed = repo.get('pushed_at', '')
    if updated:
        lines.append(f"📅 Обновлено: {updated[:10]}")
    if pushed:
        lines.append(f"🚀 Последний коммит: {pushed[:10]}")
    
    # Темы
    topics = repo.get('topics', [])
    if topics:
        lines.append(f"🏷️ Темы: {', '.join(topics[:10])}")
    
    # Ссылки
    html_url = repo.get('html_url', '')
    homepage = repo.get('homepage', '')
    
    lines.append(f"\n🔗 GitHub: {html_url}")
    if homepage:
        lines.append(f"🌐 Сайт: {homepage}")
    
    # Архивирован/заблокирован
    if repo.get('archived'):
        lines.append("⚠️ Архивирован")
    if repo.get('disabled'):
        lines.append("⚠️ Заблокирован")
    
    return '\n'.join(lines)


def format_trending_repo(repo: dict, rank: int) -> str:
    """Форматирует трендовый репозиторий"""
    lines = []
    
    full_name = repo.get('full_name', '')
    description = repo.get('description', 'Без описания')
    stars = repo.get('stargazers_count', 0)
    language = repo.get('language', '')
    html_url = repo.get('html_url', '')
    topics = repo.get('topics', [])
    
    lines.append(f"**#{rank}. {full_name}**")
    lines.append(f"📝 {description}")
    lines.append(f"⭐ Звёзды: {stars:,}")
    if language:
        lines.append(f"💻 Язык: {language}")
    if topics:
        lines.append(f"🏷️ Темы: {', '.join(topics[:5])}")
    lines.append(f"🔗 {html_url}")
    
    return '\n'.join(lines)


# ===== MCP Protocol Handlers =====

def handle_initialize(params: dict) -> dict:
    return {
        "protocolVersion": "2024-11-05",
        "capabilities": {"tools": {}},
        "serverInfo": {
            "name": "github-mcp-server",
            "version": "1.0.0"
        }
    }


def handle_tools_list() -> dict:
    return {
        "tools": [
            {
                "name": "search_repos",
                "description": "Поиск репозиториев на GitHub по ключевым словам, задачам, технологиям. Поддерживает фильтрацию по звёздам, языку, дате обновления, лицензии.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Поисковый запрос (ключевые слова, технологии, задачи)"
                        },
                        "min_stars": {
                            "type": "integer",
                            "description": "Минимальное количество звёзд",
                            "default": 0
                        },
                        "language": {
                            "type": "string",
                            "description": "Язык программирования (Python, JavaScript, Rust, Go, etc.)"
                        },
                        "license": {
                            "type": "string",
                            "description": "Лицензия (MIT, Apache-2.0, GPL-3.0, etc.)"
                        },
                        "sort": {
                            "type": "string",
                            "enum": ["stars", "forks", "updated", "help-wanted-issues"],
                            "description": "Сортировка результатов",
                            "default": "stars"
                        },
                        "per_page": {
                            "type": "integer",
                            "description": "Количество результатов (1-100)",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "get_repo_info",
                "description": "Получение подробной информации о репозитории по owner/repo",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo": {
                            "type": "string",
                            "description": "Репозиторий в формате owner/repo (например: torvalds/linux)"
                        }
                    },
                    "required": ["repo"]
                }
            },
            {
                "name": "get_trending",
                "description": "Получение трендовых репозиториев за последнее время",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "language": {
                            "type": "string",
                            "description": "Язык программирования (опционально)"
                        },
                        "since": {
                            "type": "string",
                            "enum": ["daily", "weekly", "monthly"],
                            "description": "Период",
                            "default": "weekly"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Количество результатов",
                            "default": 10
                        }
                    },
                    "required": []
                }
            },
            {
                "name": "search_by_language",
                "description": "Поиск популярных репозиториев по языку программирования",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "language": {
                            "type": "string",
                            "description": "Язык программирования (Python, JavaScript, Rust, Go, TypeScript, etc.)"
                        },
                        "min_stars": {
                            "type": "integer",
                            "description": "Минимальное количество звёзд",
                            "default": 1000
                        },
                        "per_page": {
                            "type": "integer",
                            "description": "Количество результатов (1-100)",
                            "default": 10
                        }
                    },
                    "required": ["language"]
                }
            },
            {
                "name": "search_recent",
                "description": "Поиск недавно созданных или обновлённых репозиториев по теме",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Поисковый запрос"
                        },
                        "days": {
                            "type": "integer",
                            "description": "За сколько дней искать",
                            "default": 30
                        },
                        "min_stars": {
                            "type": "integer",
                            "description": "Минимальное количество звёзд",
                            "default": 10
                        },
                        "per_page": {
                            "type": "integer",
                            "description": "Количество результатов (1-100)",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            },
            {
                "name": "get_repo_readme",
                "description": "Получение README репозитория",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo": {
                            "type": "string",
                            "description": "Репозиторий в формате owner/repo"
                        }
                    },
                    "required": ["repo"]
                }
            }
        ]
    }


def handle_tool_call(name: str, arguments: dict) -> dict:
    if name == "search_repos":
        query = arguments.get("query", "")
        min_stars = arguments.get("min_stars", 0)
        language = arguments.get("language", "")
        license_filter = arguments.get("license", "")
        sort = arguments.get("sort", "stars")
        per_page = min(arguments.get("per_page", 10), 100)
        
        # Формируем поисковый запрос
        search_parts = [query]
        
        if min_stars > 0:
            search_parts.append(f"stars:>={min_stars}")
        
        if language:
            search_parts.append(f"language:{language}")
        
        if license_filter:
            search_parts.append(f"license:{license_filter}")
        
        # Исключаем форки
        search_parts.append("fork:false")
        
        search_query = " ".join(search_parts)
        
        result = github_search(search_query, sort=sort, per_page=per_page)
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        items = result.get('items', [])
        total_count = result.get('total_count', 0)
        
        if not items:
            return {"content": [{"type": "text", "text": "📭 Репозитории не найдены."}]}
        
        text = f"🔍 Найдено репозиториев: {total_count:,}\n📄 Показано: {len(items)}\n"
        text += "=" * 60 + "\n\n"
        
        for i, repo in enumerate(items, 1):
            text += f"**{i}.**\n"
            text += format_repo(repo)
            text += "\n\n" + "-" * 40 + "\n\n"
        
        return {"content": [{"type": "text", "text": text}]}
    
    elif name == "get_repo_info":
        repo = arguments.get("repo", "")
        
        result = github_request(f"repos/{repo}")
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        if 'message' in result and result['message'] == 'Not Found':
            return {"content": [{"type": "text", "text": f"📭 Репозиторий не найден: {repo}"}]}
        
        text = format_repo(result)
        return {"content": [{"type": "text", "text": text}]}
    
    elif name == "get_trending":
        language = arguments.get("language", "")
        since = arguments.get("since", "weekly")
        limit = min(arguments.get("limit", 10), 50)
        
        # GitHub не имеет официального trending API, используем поиск
        # Ищем репозитории с большим количеством звёзд за период
        
        # Определяем дату для фильтра
        now = datetime.now()
        if since == "daily":
            date_filter = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        elif since == "weekly":
            date_filter = (now - timedelta(weeks=1)).strftime("%Y-%m-%d")
        else:  # monthly
            date_filter = (now - timedelta(days=30)).strftime("%Y-%m-%d")
        
        search_query = f"created:>{date_filter} stars:>100"
        if language:
            search_query += f" language:{language}"
        
        result = github_search(search_query, sort="stars", per_page=limit)
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        items = result.get('items', [])
        
        if not items:
            return {"content": [{"type": "text", "text": "📭 Трендовые репозитории не найдены."}]}
        
        period_names = {"daily": "день", "weekly": "неделю", "monthly": "месяц"}
        period_name = period_names.get(since, "неделю")
        
        text = f"🔥 Трендовые репозитории за {period_name}"
        if language:
            text += f" ({language})"
        text += "\n"
        text += "=" * 60 + "\n\n"
        
        for i, repo in enumerate(items, 1):
            text += format_trending_repo(repo, i)
            text += "\n\n" + "-" * 40 + "\n\n"
        
        return {"content": [{"type": "text", "text": text}]}
    
    elif name == "search_by_language":
        language = arguments.get("language", "")
        min_stars = arguments.get("min_stars", 1000)
        per_page = min(arguments.get("per_page", 10), 100)
        
        search_query = f"language:{language} stars:>={min_stars} fork:false"
        
        result = github_search(search_query, sort="stars", per_page=per_page)
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        items = result.get('items', [])
        total_count = result.get('total_count', 0)
        
        if not items:
            return {"content": [{"type": "text", "text": f"📭 Репозитории на {language} не найдены."}]}
        
        text = f"💻 Популярные репозитории на {language}\n"
        text += f"⭐ Минимум звёзд: {min_stars:,}\n"
        text += f"📊 Всего найдено: {total_count:,}\n"
        text += "=" * 60 + "\n\n"
        
        for i, repo in enumerate(items, 1):
            text += f"**{i}.**\n"
            text += format_repo(repo)
            text += "\n\n" + "-" * 40 + "\n\n"
        
        return {"content": [{"type": "text", "text": text}]}
    
    elif name == "search_recent":
        query = arguments.get("query", "")
        days = arguments.get("days", 30)
        min_stars = arguments.get("min_stars", 10)
        per_page = min(arguments.get("per_page", 10), 100)
        
        # Дата для фильтра
        date_filter = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        search_query = f"{query} created:>{date_filter} stars:>={min_stars} fork:false"
        
        result = github_search(search_query, sort="stars", per_page=per_page)
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        items = result.get('items', [])
        total_count = result.get('total_count', 0)
        
        if not items:
            return {"content": [{"type": "text", "text": f"📭 Новые репозитории по запросу '{query}' не найдены."}]}
        
        text = f"🆕 Новые репозитории по запросу '{query}'\n"
        text += f"📅 За последние {days} дней\n"
        text += f"⭐ Минимум звёзд: {min_stars}\n"
        text += f"📊 Найдено: {total_count:,}\n"
        text += "=" * 60 + "\n\n"
        
        for i, repo in enumerate(items, 1):
            text += f"**{i}.**\n"
            text += format_repo(repo)
            text += "\n\n" + "-" * 40 + "\n\n"
        
        return {"content": [{"type": "text", "text": text}]}
    
    elif name == "get_repo_readme":
        repo = arguments.get("repo", "")
        
        result = github_request(f"repos/{repo}/readme")
        
        if 'error' in result:
            return {"content": [{"type": "text", "text": f"❌ Ошибка: {result['error']}"}], "isError": True}
        
        if 'message' in result and result['message'] == 'Not Found':
            return {"content": [{"type": "text", "text": f"📭 README не найден для {repo}"}]}
        
        import base64
        content = result.get('content', '')
        try:
            readme_text = base64.b64decode(content).decode('utf-8')
        except:
            readme_text = "Не удалось декодировать README"
        
        # Ограничиваем длину
        if len(readme_text) > 3000:
            readme_text = readme_text[:3000] + "\n\n... (обрезано)"
        
        text = f"📄 README для **{repo}**\n\n"
        text += readme_text
        
        return {"content": [{"type": "text", "text": text}]}
    
    else:
        return {"content": [{"type": "text", "text": f"❌ Неизвестный инструмент: {name}"}], "isError": True}


# ===== MCP JSON-RPC Handler =====

def handle_request(request: dict) -> dict:
    method = request.get("method", "")
    params = request.get("params", {})
    request_id = request.get("id")
    
    try:
        if method == "initialize":
            result = handle_initialize(params)
        elif method == "tools/list":
            result = handle_tools_list()
        elif method == "tools/call":
            tool_name = params.get("name", "")
            arguments = params.get("arguments", {})
            result = handle_tool_call(tool_name, arguments)
        elif method == "ping":
            result = {}
        else:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"}
            }
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": result
        }
    
    except Exception as e:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32603, "message": f"Internal error: {str(e)}"}
        }


def main():
    """Главный цикл MCP сервера"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        
        try:
            request = json.loads(line)
            response = handle_request(request)
            print(json.dumps(response), flush=True)
        except json.JSONDecodeError:
            error_response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"}
            }
            print(json.dumps(error_response), flush=True)
        except Exception as e:
            error_response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32603, "message": f"Internal error: {str(e)}"}
            }
            print(json.dumps(error_response), flush=True)


if __name__ == "__main__":
    main()
