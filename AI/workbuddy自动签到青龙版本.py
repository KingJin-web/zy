#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
WorkBuddy + Trae 每日签到 —— 青龙面板版 (纯标准库, 无第三方依赖, 多账号)
================================================================================
本脚本是 workbuddy_checkin.py (本机 GUI 管理器) 的**青龙对端**:
  - 账号格式、接口、头部、续期方式全部与 GUI 端保持一致, 直接吃 GUI「导出青龙」的内容。
  - 只依赖 Python 标准库, 上传到青龙 scripts 目录即可跑。
workbuddy 登录下载地址：https://www.workbuddy.cn/events/invite?inviteCode=7yvrqki851h5pu
点链接登录下载可得2000积分
不会抓包此脚本可配合 https://pan.quark.cn/s/76f39f2671d2 里面的本地版获取token等信息
--------------------------------------------------------------------------------
一、部署步骤
--------------------------------------------------------------------------------
  1) 把本文件上传到青龙的 scripts 目录 (例如 /ql/data/scripts/workbuddy自动签到青龙版本.py)

  2) 在青龙「环境变量」里新建账号变量。**推荐统一变量 WB_TRAE_ACCOUNTS**:
       名称: WB_TRAE_ACCOUNTS
       值  : 直接粘贴 GUI「导出青龙」第一块的内容 (可多行, 每行一个账号)

     行格式 (与 GUI build_qinglong_unified 一致):
       wb:uid#备注@accessToken|refreshToken|expiresAt|enterpriseId|domain
       wb:global:uid#备注@accessToken|refreshToken|expiresAt|enterpriseId|domain
       trae:userId#备注@accessToken|refreshToken|expiresAt|deviceId
     前缀说明: wb:/trae: = 国内版; 带 :global: = 国际版。

     (也兼容分产品变量 WB_ACCOUNTS / TRAE_ACCOUNTS, 以及早期那种
      「ACCESS_TOKEN#UID#备注」的单账号旧格式, 内容放哪个变量都行。)

  3) 「定时任务」新建:
       名称: WorkBuddy签到
       命令: task wb_trae_qinglong.py        (或 python3 /ql/data/scripts/wb_trae_qinglong.py)
       定时: 30 9 * * *                       (每天 09:30, 按需改)

  4) (可选) 通知: 青龙「通知设置」里配好任意一种渠道即可 —— 脚本会自动调用
     青龙内置的 notify/sendNotify 推送结果。若两者都不可用, 且配了
     WXPUSHER_APP_TOKEN + WXPUSHER_UID, 会兜底走 WxPusher。

  5) (可选, 强烈建议) 令牌轮换回写: refreshToken 刷新后会轮换, 环境变量里的旧值
     就会失效。若在青龙再配两条变量, 脚本刷新成功后会把最新账号行**自动写回**
     WB_TRAE_ACCOUNTS, 实现长期无人值守:
       QL_BASE_URL  = http://127.0.0.1:5700   (青龙地址, 本机就是容器内端口)
       QL_TOKEN     = 青龙「应用管理 → 应用」里生成的 token
     不配也能跑, 只是刷新后需要回本机 GUI 重新导出一次。

--------------------------------------------------------------------------------
二、命令行开关
--------------------------------------------------------------------------------
  python wb_trae_qinglong.py                # 正常签到 + 推送
  python wb_trae_qinglong.py --dry-run      # 只读: 查签到状态/积分, 不签到不刷新
  python wb_trae_qinglong.py --no-notify    # 不推送
  python wb_trae_qinglong.py --selftest     # 自检: 打印解析出的账号 + 探测接口连通
  python wb_trae_qinglong.py --only wb      # 只跑 WorkBuddy (或 --only trae)
  python wb_trae_qinglong.py --update-env   # 即使没刷新, 也把当前账号行回写环境变量

--------------------------------------------------------------------------------
三、接口对照 (实测来源: 本机 GUI workbuddy_checkin.py 抓包与验证, 2026-10)
--------------------------------------------------------------------------------
  WorkBuddy (国内版 cn / 国际版 global)
    鉴权头   Authorization: Bearer <accessToken>          ← 必须带 Bearer
             X-User-Id / X-Enterprise-Id / X-Tenant-Id / X-Domain
             国际版额外带 X-Product: SaaS
    UA       CLI/2.63.2 CodeBuddy/2.63.2
    计费域   cn:     https://www.workbuddy.cn  (回退 https://www.codebuddy.cn)
             global: https://www.workbuddy.ai  (无回退)
    X-Domain 取账号行里的 domain 字段 (可能为 www.codebuddy.cn), 缺省用区域默认域
    查状态   POST /v2/billing/meter/checkin-activity-status → data.today_checked_in
             (失败回退 /v2/billing/meter/checkin-status)
    签到     POST /v2/billing/meter/daily-checkin           → data.credit / data.streak_days
    积分     POST /v2/billing/meter/get-user-resource       → data.Response.Data.TotalDosage
    续期     POST /v2/plugin/auth/token/refresh  (三种变体依次尝试, 见 wb_refresh)
    会话失效 code 12153 / "Offline user session not found" / invalid_grant → 需重新登录

  Trae (仅国内版 cn 支持)
    鉴权头   Authorization: Cloud-IDE-JWT <accessToken>
             X-User-Region: CN, x-device-id: <账号行第 4 段>
    查状态   POST https://api.trae.cn/trae/api/v2/ug/checkin_credits/status → checked_in
    领取     POST https://api.trae.cn/trae/api/v2/ug/checkin_credits/claim
    积分     POST https://api.trae.cn/trae/api/v2/pay/ide_user_ent_usage
    续期     POST https://api.trae.com.cn/cloudide/api/v3/trae/oauth/ExchangeToken
             (ClientID/ClientSecret 内置; 返回 Result.Token / Result.RefreshToken /
              Result.BoundDeviceID —— 绑定的设备号会随环境变量一起回写)
    ⚠️ x-device-id 是「一设备一天一次」去重键, 且服务端只认 16 位 Aha 数字号;
       UUID/随机串会被判为非客户端设备, 返回**误导性的 9074「当前参与用户太多」**。
       所以设备号必须用 GUI 导出时带上的那一段, 不要在青龙里手改。
    错误码   code=1001 认证失败 / code=9074 服务端限流(会退避重试)
    国际版   未支持 (api.trae.ai 路径与 ClientID 与国内版不同), 会提示跳过。

--------------------------------------------------------------------------------
四、其它
--------------------------------------------------------------------------------
  - 签到接口是幂等的: 重复跑不会重复发积分, 多账号、多定时任务都不用担心。
  - accessToken 是 JWT (约 28 天), refreshToken 约 30 天。脚本会在到期前 7 天自动续期;
    续期失败或会话被清理时会明确提示「请回本机 GUI 重新登录并重新导出」。
  - ⚠️ 同一账号只能有一个 owner: 已导出给青龙的账号, GUI 侧会标为「青龙托管」并跳过
    本机签到。两端同时刷新会互抢 refreshToken, 谁刷谁把对方踢下线。
  - 本地调试: 环境变量都没配时, 会自动读取**脚本同目录**的 wb_trae_accounts.txt
    (即 GUI「导出青龙 → 存文件」的产物); 也可用 --file 指定路径。
"""

import base64
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

# ============================ 环境变量名 ============================
ENV_UNIFIED = "WB_TRAE_ACCOUNTS"     # 统一变量(推荐): 每行一个账号, 行首 wb:/trae: 前缀
ENV_WB = "WB_ACCOUNTS"               # 分产品变量: 只要 WorkBuddy 账号行
ENV_TRAE = "TRAE_ACCOUNTS"           # 分产品变量: 只要 Trae 账号行
ENV_OLD_MULTI = "WORKBUDDY"          # 旧格式多账号: 每行 ACCESS_TOKEN#UID#备注
ENV_OLD_TOKEN = "WORKBUDDY_ACCESS_TOKEN"
ENV_OLD_UID = "WORKBUDDY_UID"
ENV_FILE = "WB_TRAE_ACCOUNTS_FILE"   # 本地账号文件路径(调试用)

ENV_WXPUSHER_TOKEN = "WXPUSHER_APP_TOKEN"
ENV_WXPUSHER_UID = "WXPUSHER_UID"
WXPUSHER_API = "https://wxpusher.zjiecode.com/api/send/message"

# 青龙 API (可选, 用于把刷新后的新令牌回写环境变量)
ENV_QL_BASE = ("QL_BASE_URL", "QINGLONG_URL", "QL_URL")
ENV_QL_TOKEN = ("QL_TOKEN", "QINGLONG_TOKEN", "QL_AUTHORIZATION")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_ACCOUNT_FILES = ("wb_trae_accounts.txt", "workbuddy_accounts.txt")

# ============================ 通用常量 ============================
REGIONS = ("cn", "global")
DEFAULT_REGION = "cn"
REGION_NAMES = {"cn": "国内版", "global": "国际版"}
PRODUCT_NAMES = {"workbuddy": "WorkBuddy", "trae": "Trae"}

REFRESH_AHEAD = 7 * 86400     # 距过期不足 7 天则提前续期
TRAE_CLAIM_RETRIES = 3        # 9074 限流退避重试次数
TRAE_DEAD_MARKERS = ("云桥", "未登录", "认证失败")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("wb-trae-checkin")

# ============================ WorkBuddy 常量 ============================
WB_REGIONS = {
    "cn": {
        "auth_base": "https://copilot.tencent.com",   # /v2/plugin/auth/*
        "api_base": "https://www.workbuddy.cn",       # /v2/billing/meter/*
        "api_fallback": "https://www.codebuddy.cn",   # 计费域回退
        "domain": "www.workbuddy.cn",
        "platform": "workbuddy",
    },
    "global": {
        "auth_base": "https://www.workbuddy.ai",
        "api_base": "https://www.workbuddy.ai",
        "api_fallback": "",                           # 无回退域
        "domain": "www.workbuddy.ai",
        "platform": "workbuddy-ai",
    },
}
WB_PLUGIN_PREFIX = "/v2/plugin"
WB_METER_PREFIX = "/v2/billing/meter"
WB_UA = "CLI/2.63.2 CodeBuddy/2.63.2"
WB_INTL_PRODUCT_HEADER = "SaaS"       # 国际版计费请求额外头
WB_DEAD_MARKERS = ("offline user session not found", "12153", "invalid_grant")

# ============================ Trae 常量 ============================
TRAE_CN = {
    "api_base": "https://api.trae.cn",
    "auth_base": "https://api.trae.com.cn",
    "client_id": "en1oxy7wnw8j9n",
    "client_secret": "-",
    "user_region": "CN",
}
TRAE_UA = "Trae/0.1.43"
TRAE_RATE_LIMIT_CODE = 9074        # 服务端限流 (含误导性的设备号不合法)
TRAE_AUTH_FAIL_CODE = 1001         # 认证失败
TRAE_REFRESH_INVALID_CODE = 20101  # refreshToken 失效
TRAE_GLOBAL_UNSUPPORTED_MSG = (
    "Trae 国际版未支持 (api.trae.ai 的签到路径与 ClientID 与国内版不同), 已跳过")


def norm_region(value) -> str:
    r = str(value or "").strip().lower()
    return r if r in REGIONS else DEFAULT_REGION


def wb_region_conf(region) -> dict:
    return WB_REGIONS[norm_region(region)]


# ============================ 账号解析 ============================
def _split_prefix(line):
    """拆行首前缀, 返回 (product, region, 剩余部分)。

    支持: wb: / trae: (国内版)、wb:global: / trae:global: / wb:cn: (显式区域)。
    无前缀的按 WorkBuddy 国内版处理 (兼容旧导出)。
    """
    head, sep, rest = line.partition(":")
    if sep and head.strip().lower() in ("wb", "workbuddy", "trae"):
        product = "workbuddy" if head.strip().lower() in ("wb", "workbuddy") else "trae"
        # 可选的区域段
        h2, sep2, rest2 = rest.partition(":")
        if sep2 and h2.strip().lower() in REGIONS:
            return product, h2.strip().lower(), rest2
        return product, DEFAULT_REGION, rest
    return "workbuddy", DEFAULT_REGION, line


def parse_line(line, src=""):
    """解析一行账号, 返回 dict 或 None。

    新格式: [prefix:]uid#备注@accessToken|refreshToken|expiresAt|enterpriseId|domain
       WorkBuddy 令牌段 5 段; Trae 令牌段 4 段 (末段为 deviceId)。
    旧格式: accessToken#uid#备注   (早期脚本的写法, 无 refreshToken)
    """
    line = (line or "").strip()
    if not line or line.startswith("#"):
        return None

    if "@" not in line:
        # 旧格式: ACCESS_TOKEN#UID#备注
        parts = [p.strip() for p in line.split("#")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            return None
        conf = wb_region_conf(DEFAULT_REGION)
        return {
            "product": "workbuddy", "region": DEFAULT_REGION, "id": parts[1],
            "note": (parts[2] if len(parts) > 2 else "") or "(未备注)",
            "accessToken": parts[0], "refreshToken": "", "expiresAt": 0,
            "enterpriseId": "", "domain": conf["domain"], "deviceId": "",
            "src": src or "(旧格式)", "raw_index": None,
        }

    product, region, rest = _split_prefix(line)
    left, _, token_seg = rest.partition("@")
    uid, _, note = left.partition("#")
    uid = uid.strip()
    if not uid or not token_seg.strip():
        return None
    f = token_seg.split("|")

    def pick(i):
        return f[i].strip() if len(f) > i else ""

    try:
        expires_at = int(pick(2) or 0)
    except ValueError:
        expires_at = 0

    acc = {
        "product": product, "region": norm_region(region), "id": uid,
        "note": note.strip() or "(未备注)",
        "accessToken": pick(0), "refreshToken": pick(1), "expiresAt": expires_at,
        "enterpriseId": "", "domain": "", "deviceId": "",
        "src": src or "(环境变量)", "raw_index": None,
    }
    if product == "workbuddy":
        acc["enterpriseId"] = pick(3)
        acc["domain"] = pick(4) or wb_region_conf(region)["domain"]
    else:
        acc["deviceId"] = pick(3)
    return acc


def _read_env_lines(*names):
    """按顺序取第一个非空环境变量, 返回 (变量名, 行列表)。"""
    for name in names:
        raw = (os.environ.get(name) or "").strip()
        if raw:
            return name, [ln for ln in raw.splitlines() if ln.strip()]
    return "", []


def local_account_file(explicit=""):
    """本地账号文件路径 (调试用): 显式 > 环境变量 > 脚本同目录约定文件名。"""
    if explicit:
        return explicit if os.path.isfile(explicit) else ""
    env_path = (os.environ.get(ENV_FILE) or "").strip()
    if env_path and os.path.isfile(env_path):
        return env_path
    for name in LOCAL_ACCOUNT_FILES:
        p = os.path.join(SCRIPT_DIR, name)
        if os.path.isfile(p):
            return p
    return ""


def load_accounts(explicit_file=""):
    """加载账号。优先级: 环境变量 > 本地文件 (本地文件仅作调试兜底)。"""
    lines, src = [], ""
    for name in (ENV_UNIFIED, ENV_WB, ENV_TRAE):
        var, ls = _read_env_lines(name)
        if ls:
            lines, src = ls, "<env:%s>" % var
            break
    if not lines:
        var, ls = _read_env_lines(ENV_OLD_MULTI)
        if ls:
            lines, src = ls, "<env:%s>" % var
    if not lines:
        tok = (os.environ.get(ENV_OLD_TOKEN) or "").strip()
        uid = (os.environ.get(ENV_OLD_UID) or "").strip()
        if tok and uid:
            lines, src = ["%s#%s#(env单账号)" % (tok, uid)], "<env:%s>" % ENV_OLD_TOKEN
    if not lines:
        path = local_account_file(explicit_file)
        if path:
            try:
                with open(path, "r", encoding="utf-8") as fp:
                    lines = [ln for ln in fp.read().splitlines() if ln.strip()]
                src = path
                log.warning("未配置账号环境变量, 回退读取本地文件(仅供调试): %s", path)
            except OSError as e:
                log.error("读取本地账号文件失败 %s: %s", path, e)
    if not lines:
        return [], ""

    accounts, seen = [], set()
    for i, ln in enumerate(lines):
        acc = parse_line(ln, src)
        if not acc:
            log.warning("第 %d 行无法解析, 已跳过 (前 32 字符: %s)", i + 1, ln[:32])
            continue
        if not acc["accessToken"]:
            log.warning("第 %d 行缺少 accessToken, 已跳过", i + 1)
            continue
        key = (acc["product"], acc["region"], acc["id"])
        if key in seen:
            log.warning("第 %d 行与前面账号重复 (%s), 已跳过", i + 1, account_label(acc))
            continue
        seen.add(key)
        acc["raw_index"] = i
        acc["raw_line"] = ln
        accounts.append(acc)
    return accounts, src


def account_label(acc) -> str:
    prod = PRODUCT_NAMES.get(acc["product"], acc["product"])
    tag = "(%s)" % REGION_NAMES[acc["region"]] if acc["region"] != DEFAULT_REGION else ""
    return "%s%s·%s" % (prod, tag, acc["note"])


def account_key(acc) -> str:
    return "%s:%s:%s" % (acc["product"], acc["region"], acc["id"])


def build_line(acc) -> str:
    """把账号重新拼回青龙行格式 (回写环境变量 / 通知展示用)。"""
    prefix = "wb" if acc["product"] == "workbuddy" else "trae"
    if acc["region"] != DEFAULT_REGION:
        prefix = "%s:%s" % (prefix, acc["region"])
    note = str(acc.get("note") or "")
    for ch in ("#", "@", "|", "\n", "\r"):
        note = note.replace(ch, "_")
    seg = [acc.get("accessToken") or "", acc.get("refreshToken") or "",
           str(int(acc.get("expiresAt") or 0))]
    seg.append(acc.get("enterpriseId") or "" if acc["product"] == "workbuddy"
               else acc.get("deviceId") or "")
    if acc["product"] == "workbuddy":
        seg.append(acc.get("domain") or wb_region_conf(acc["region"])["domain"])
    return "%s:%s#%s@%s" % (prefix, acc["id"], note, "|".join(seg))


# ============================ HTTP / JWT ============================
def http_request(method, url, headers=None, body=None, timeout=25):
    """返回 (status, parsed_json_or_None, raw_text)。网络异常 status=0。"""
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            data = body.encode("utf-8")
        else:
            data = body
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = getattr(resp, "status", 200) or 200
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode("utf-8", "replace")
        except Exception:
            raw = ""
        status = e.code
    except Exception as e:
        return 0, None, str(e)
    try:
        return status, json.loads(raw), raw
    except Exception:
        return status, None, raw


def jwt_payload(token):
    """解析 JWT payload (不校验签名), 失败返回 {}。"""
    try:
        part = token.split(".")[1]
        part += "=" * (-len(part) % 4)
        obj = json.loads(base64.urlsafe_b64decode(part).decode("utf-8", "replace"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def jwt_exp(token):
    """取 JWT 的 exp (秒), 失败返回 None。"""
    try:
        exp = jwt_payload(token).get("exp")
        return int(exp) if exp else None
    except (TypeError, ValueError):
        return None


def norm_ts(value):
    """时间戳归一为秒; >1e12 视为毫秒。"""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if f <= 0:
        return None
    return int(f / 1000) if f > 1e12 else int(f)


def mask_token(s) -> str:
    if not s:
        return "(空)"
    return "%s…%s (len=%d)" % (s[:8], s[-6:], len(s))


def one_line(text, limit=120) -> str:
    """压成单行短文本 —— 服务端有时回 HTML 错误页, 直接塞进日志会很难看。"""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    return s[:limit] + ("…" if len(s) > limit else "")


def http_fail_hint(status, raw) -> str:
    """给失败结果补一句人话建议。"""
    low = str(raw or "").lower()
    if status == 0:
        return "网络不可达, 请检查青龙所在机器的网络/代理"
    if status in (401, 403):
        return "令牌失效, 请回本机 GUI 重新登录该账号并重新导出"
    if any(m in low for m in WB_DEAD_MARKERS):
        return "会话已被服务端清理, 请回本机 GUI 重新登录该账号"
    if status == 404:
        return "接口返回 404, 可能账号区域/域名不匹配 (cn 与 global 别弄混)"
    return ""


def unauth_msg(refresh_err="") -> str:
    """401/令牌失效时的统一话术 (带上续期失败原因, 方便定位)。"""
    tail = "请回本机 GUI 重新登录该账号并重新导出给青龙"
    if refresh_err:
        return "令牌失效(401) 且自动续期失败: %s → %s" % (one_line(refresh_err, 100), tail)
    return "令牌失效(401), 自动续期未成功 → %s" % tail


# ============================ WorkBuddy ============================
def _wb_headers(acc, with_auth=True):
    conf = wb_region_conf(acc.get("region"))
    h = {"User-Agent": WB_UA, "Accept": "application/json", "Content-Type": "application/json"}
    if with_auth:
        h["Authorization"] = "Bearer " + (acc.get("accessToken") or "")   # 必须带 Bearer
        if acc.get("id"):
            h["X-User-Id"] = acc["id"]
        if acc.get("enterpriseId"):
            h["X-Enterprise-Id"] = acc["enterpriseId"]
            h["X-Tenant-Id"] = acc["enterpriseId"]
        h["X-Domain"] = acc.get("domain") or conf["domain"]
        if conf["platform"] != "workbuddy":
            h["X-Product"] = WB_INTL_PRODUCT_HEADER
    return h


def _wb_bases(acc):
    """计费域候选: 区域主域 → 账号自带 domain → 区域回退域 (去重)。"""
    conf = wb_region_conf(acc.get("region"))
    bases = [conf["api_base"]]
    dom = str(acc.get("domain") or "").strip()
    if dom and "/" not in dom and "." in dom:
        bases.append("https://" + dom)
    if conf["api_fallback"]:
        bases.append(conf["api_fallback"])
    out = []
    for b in bases:
        if b and b not in out:
            out.append(b)
    return out


def _wb_meter_post(path, acc):
    """计费接口: 主域失败才换域重试 (401/403 直接返回, 换域没意义)。"""
    last = (0, None, "")
    for base in _wb_bases(acc):
        s, b, raw = http_request("POST", base + path, _wb_headers(acc), "{}")
        if s in (401, 403):
            return s, b, raw
        if s == 200 and b and b.get("code") in (0, 200):
            return s, b, raw
        last = (s, b, raw)
        if s == 0 or s in (404, 405) or b is None:
            continue     # 只有网络层/端点不存在才值得换域
        return s, b, raw
    return last


def _wb_is_dead(sb) -> bool:
    raw = json.dumps(sb or {}, ensure_ascii=False).lower()
    return any(m in raw for m in WB_DEAD_MARKERS)


def _wb_ok(s, b) -> bool:
    return s == 200 and bool(b) and b.get("code") in (0, 200)


def _wb_data_str(sb) -> str:
    b = sb or {}
    return str(b.get("msg") or b.get("message") or "")


def wb_status(acc):
    """查今日签到状态。返回 (ok, data, err)。"""
    s, b, raw = _wb_meter_post(WB_METER_PREFIX + "/checkin-activity-status", acc)
    if s in (401, 403):
        return None, None, "unauthorized"
    if _wb_is_dead(b):
        return None, None, "dead"
    if not _wb_ok(s, b):
        s2, b2, raw2 = _wb_meter_post(WB_METER_PREFIX + "/checkin-status", acc)
        if s2 in (401, 403):
            return None, None, "unauthorized"
        if _wb_is_dead(b2):
            return None, None, "dead"
        if _wb_ok(s2, b2):
            return True, b2.get("data") or {}, ""
        err = one_line(_wb_data_str(b2) or "HTTP %s %s" % (s2, raw2))
        hint = http_fail_hint(s if s else s2, raw if s else raw2)
        return None, None, (err + (" | " + hint if hint else ""))[:160]
    return True, b.get("data") or {}, ""


def wb_claim(acc):
    """执行签到。返回 (ok, data, err); data 里 already=True 表示幂等命中。"""
    s, b, raw = _wb_meter_post(WB_METER_PREFIX + "/daily-checkin", acc)
    if s in (401, 403):
        return None, None, "unauthorized"
    if _wb_is_dead(b):
        return None, None, "dead"
    if _wb_ok(s, b):
        return True, b.get("data") or {}, ""
    msg = _wb_data_str(b)
    if "已签到" in msg or "repeat" in msg.lower() or "already" in msg.lower():
        return True, {"already": True}, ""
    hint = http_fail_hint(s, raw)
    return None, None, one_line("%s%s" % (msg or "HTTP %s %s" % (s, raw),
                                          (" | " + hint) if hint else ""), 160)


def wb_credits(acc):
    """查总积分。优先 TotalDosage, 再兜底几种可能的字段。"""
    s, b, _ = _wb_meter_post(WB_METER_PREFIX + "/get-user-resource", acc)
    if not _wb_ok(s, b):
        return None
    data = b.get("data") or {}
    total = ((data.get("Response") or {}).get("Data") or {}).get("TotalDosage")
    if total is None:
        accts = ((data.get("Response") or {}).get("Data") or {}).get("Accounts") or []
        acc_sum, seen = 0.0, False
        for a in accts:
            for f in ("CycleCapacityRemainPrecise", "CycleCapacityRemain",
                      "CapacityRemainPrecise", "CapacityRemain"):
                if a.get(f) is not None:
                    try:
                        acc_sum += float(a[f])
                        seen = True
                    except (TypeError, ValueError):
                        pass
                    break
        if seen:
            total = acc_sum
    if total is None:
        total = data.get("credits") or data.get("totalCredits") or data.get("balance")
    try:
        return int(round(float(total))) if total is not None else None
    except (TypeError, ValueError):
        return None


def wb_refresh(acc):
    """令牌续期 (三种变体依次尝试)。返回 (ok, msg)。"""
    rt = acc.get("refreshToken")
    if not rt:
        return False, "无 refreshToken, 无法自动续期"
    conf = wb_region_conf(acc.get("region"))
    path = WB_PLUGIN_PREFIX + "/auth/token/refresh"
    variants = [
        (conf["api_base"], {"X-Refresh-Token": rt}, "{}"),
        (conf["auth_base"], {"X-Refresh-Token": rt}, "{}"),
        (conf["auth_base"], {}, json.dumps({"refreshToken": rt})),
    ]
    seen, last_err = set(), "未知"
    for base, extra, body in variants:
        key = (base, "body" if extra == {} else "header")
        if key in seen:
            continue
        seen.add(key)
        headers = _wb_headers(acc, with_auth=False)
        headers.update(extra)
        s, b, raw = http_request("POST", base + path, headers, body)
        b = b or {}
        d = b.get("data") or {}
        new_at = d.get("accessToken") or d.get("access_token")
        if s == 200 and b.get("code") in (0, 200) and new_at:
            now = int(time.time())
            acc["accessToken"] = new_at
            if d.get("refreshToken") or d.get("refresh_token"):
                acc["refreshToken"] = d.get("refreshToken") or d.get("refresh_token")
            exp = norm_ts(d.get("expiresAt") or d.get("expires_at"))
            if not exp and (d.get("expiresIn") or d.get("expires_in")):
                exp = now + int(d.get("expiresIn") or d.get("expires_in"))
            exp = exp or jwt_exp(new_at) or 0
            acc["expiresAt"] = exp
            acc["refreshed"] = True
            return True, "续期成功, 新令牌有效期至 %s" % (
                datetime.fromtimestamp(exp).strftime("%Y-%m-%d %H:%M") if exp else "未知")
        last_err = one_line("HTTP %s code=%s %s" % (s, b.get("code"),
                                                    _wb_data_str(b) or raw), 120)
        if _wb_is_dead(b) or (s in (401, 403) and "token" in str(raw).lower()):
            return False, "会话已被服务端清理 (%s)" % last_err[:80]
    return False, last_err[:140]


def checkin_workbuddy(acc, dry=False):
    """WorkBuddy 签到主流程。返回结果 dict。"""
    res = {"ok": None, "msg": "", "before": None, "after": None, "gained": None,
           "refreshed": False, "skipped": False}

    # 到期前 7 天预续期 (dry-run 不动令牌)
    exp = acc.get("expiresAt") or jwt_exp(acc.get("accessToken")) or 0
    now = int(time.time())
    if exp and exp - now < REFRESH_AHEAD:
        if dry:
            res["msg"] = "[dry-run] 令牌将于 %s 到期, 正式运行会先续期" % (
                datetime.fromtimestamp(exp).strftime("%Y-%m-%d"))
            log.info("账号[%s] 令牌剩余不足 7 天, dry-run 跳过续期", acc["note"])
        else:
            log.info("账号[%s] 令牌将于 %s 到期, 先续期...",
                     acc["note"], datetime.fromtimestamp(exp).strftime("%Y-%m-%d"))
            rok, msg = wb_refresh(acc)
            log.info("账号[%s] 续期: %s", acc["note"], msg)
            res["refreshed"] = rok
            if not rok and exp <= now:
                res["ok"] = False
                res["msg"] = "令牌已过期且续期失败: %s" % msg
                return res

    if dry:
        ok, data, err = wb_status(acc)
        if err == "unauthorized":
            res["ok"] = False
            res["msg"] = unauth_msg()
            return res
        if err == "dead":
            res["ok"] = False
            res["msg"] = "会话已被服务端清理, 请回本机 GUI 重新登录"
            return res
        if not ok:
            res["ok"] = False
            res["msg"] = "查签到状态失败: %s" % err
            return res
        checked = bool(data.get("today_checked_in") or data.get("todayCheckedIn"))
        total = wb_credits(acc)
        res["ok"] = True
        res["before"] = res["after"] = total
        res["msg"] = "[dry-run] 今日%s | 当前总积分 %s" % (
            "已签到" if checked else "未签到", "—" if total is None else total)
        log.info("账号[%s] %s", acc["note"], res["msg"])
        return res

    before = wb_credits(acc)
    res["before"] = before
    auth_err = ""
    ok, data, err = wb_status(acc)
    if err == "unauthorized":
        rok, msg = wb_refresh(acc)
        log.info("账号[%s] 状态查询遇 401, 续期: %s", acc["note"], msg)
        if rok:
            res["refreshed"] = True
            ok, data, err = wb_status(acc)
        else:
            auth_err = msg
    if err == "dead":
        res["ok"] = False
        res["msg"] = "会话已被服务端清理, 请回本机 GUI 重新登录"
        return res
    if not ok:
        res["ok"] = False
        res["msg"] = (unauth_msg(auth_err) if err == "unauthorized"
                      else "查签到状态失败: %s" % err)
        return res

    if data.get("today_checked_in") or data.get("todayCheckedIn"):
        total = wb_credits(acc)
        res["ok"] = True
        res["after"] = total
        res["gained"] = (total - before) if (total is not None and before is not None) else 0
        res["msg"] = "今日已签到(幂等命中)"
        return res

    if data.get("active") is False:
        res["skipped"] = True
        res["ok"] = True
        res["msg"] = "活动未进行中, 跳过"
        return res

    ok, cdata, err = wb_claim(acc)
    if err == "unauthorized":
        rok, msg = wb_refresh(acc)
        log.info("账号[%s] 领取遇 401, 续期: %s", acc["note"], msg)
        if rok:
            res["refreshed"] = True
            ok, cdata, err = wb_claim(acc)
        else:
            auth_err = msg
    if err == "dead":
        res["ok"] = False
        res["msg"] = "会话已被服务端清理, 请回本机 GUI 重新登录"
        return res
    if not ok:
        res["ok"] = False
        res["msg"] = (unauth_msg(auth_err) if err == "unauthorized"
                      else "签到失败: %s" % err)
        return res

    credit = int(cdata.get("credit") or 0)
    streak = cdata.get("streak_days") or cdata.get("streakDays")
    after = wb_credits(acc)
    res["ok"] = True
    res["after"] = after
    res["gained"] = credit if credit else ((after - before)
                                           if (after is not None and before is not None) else None)
    if cdata.get("already"):
        res["msg"] = "今日已签到(幂等命中)"
    else:
        res["msg"] = "签到成功 +%d 积分%s" % (credit, ", 连续 %s 天" % streak if streak else "")
    return res


# ============================ Trae ============================
def _trae_headers(acc):
    h = {
        "User-Agent": TRAE_UA,
        "Content-Type": "application/json",
        "Authorization": "Cloud-IDE-JWT " + (acc.get("accessToken") or ""),
        "X-User-Region": TRAE_CN["user_region"],
    }
    if acc.get("deviceId"):
        h["x-device-id"] = acc["deviceId"]
    return h


def _trae_post(path, acc):
    return http_request("POST", TRAE_CN["api_base"] + path, _trae_headers(acc), "{}")


def trae_status(acc):
    s, b, raw = _trae_post("/trae/api/v2/ug/checkin_credits/status", acc)
    b = b or {}
    code = b.get("code")
    if code == TRAE_AUTH_FAIL_CODE or s in (401, 403):
        return None, None, "unauthorized"
    if s != 200 or (code not in (0, 200, None)
                    and b.get("checked_in") is None and b.get("data") is None):
        msg = one_line(b.get("message") or b.get("Message") or raw or "HTTP %s" % s, 120)
        return None, None, "code=%s %s" % (code, msg)
    return True, b, ""


def trae_claim(acc):
    """领取。err='rate_limited' 表示 9074 可退避重试。"""
    s, b, raw = _trae_post("/trae/api/v2/ug/checkin_credits/claim", acc)
    b = b or {}
    code = b.get("code")
    msg = str(b.get("message") or b.get("Message") or "")
    if code == TRAE_AUTH_FAIL_CODE:
        return None, None, "unauthorized"
    if code == TRAE_RATE_LIMIT_CODE:
        return None, None, "rate_limited"
    data = b.get("data")
    if data is None:
        data = b.get("Result")
    if not isinstance(data, dict):
        data = {}
    if any(k in msg for k in ("已签到", "已领取", "明日再来")):
        return True, {"already": True}, ""
    if code in (0, 200, None) and (b.get("success") or data.get("success") or data):
        return True, data, ""
    return None, None, "code=%s %s" % (code, one_line(msg or "HTTP %s %s" % (s, raw), 140))


def trae_credits(acc):
    """查积分: 汇总 entitlement pack 的 credits_limit。"""
    s, b, _ = _trae_post("/trae/api/v2/pay/ide_user_ent_usage", acc)
    b = b or {}
    packs = (b.get("user_entitlement_pack_list")
             or (b.get("data") or {}).get("user_entitlement_pack_list") or [])
    total, seen = 0, False
    for pk in packs:
        quota = (pk.get("entitlement_base_info") or {}).get("quota") or pk.get("quota") or {}
        limit = quota.get("credits_limit") or 0
        try:
            if limit:
                total += int(limit)
                seen = True
        except (TypeError, ValueError):
            continue
    return total if seen else None


def trae_refresh(acc):
    """ExchangeToken 续期 (refreshToken 会轮换)。返回 (ok, msg)。"""
    rt = acc.get("refreshToken")
    if not rt:
        return False, "无 refreshToken, 无法自动续期"
    s, b, raw = http_request(
        "POST", TRAE_CN["auth_base"] + "/cloudide/api/v3/trae/oauth/ExchangeToken",
        {"Content-Type": "application/json", "User-Agent": TRAE_UA},
        {"ClientID": TRAE_CN["client_id"], "RefreshToken": rt,
         "ClientSecret": TRAE_CN["client_secret"], "UserID": acc.get("id") or ""})
    b = b or {}
    res = b.get("Result") or b.get("data") or {}
    new_at = res.get("Token") or res.get("AccessToken")
    if not new_at:
        err = ((b.get("ResponseMetadata") or {}).get("Error") or {}).get("Code")
        if err == TRAE_REFRESH_INVALID_CODE or err:
            return False, "refreshToken 已失效 (Error.Code=%s) → 请回本机 GUI 重新登录" % err
        return False, "续期失败 HTTP %s %s" % (s, one_line(raw, 100))
    now = int(time.time())
    acc["accessToken"] = new_at
    if res.get("RefreshToken"):
        acc["refreshToken"] = res["RefreshToken"]
    if res.get("BoundDeviceID"):
        acc["deviceId"] = str(res["BoundDeviceID"])     # 设备号随续期绑定, 必须一起回写
        acc["deviceIdSource"] = "服务端 BoundDeviceID"
    acc["expiresAt"] = norm_ts(res.get("TokenExpireAt") or res.get("expiresAt")) or (now + 3600)
    acc["refreshed"] = True
    return True, "续期成功"


def checkin_trae(acc, dry=False):
    """Trae 签到主流程。返回结果 dict。"""
    res = {"ok": None, "msg": "", "before": None, "after": None, "gained": None,
           "refreshed": False, "skipped": False}

    if acc["region"] != "cn":
        res["ok"] = None
        res["skipped"] = True
        res["msg"] = TRAE_GLOBAL_UNSUPPORTED_MSG
        log.warning("账号[%s] %s", acc["note"], res["msg"])
        return res

    dev = acc.get("deviceId") or ""
    if not re.fullmatch(r"\d{16}", dev):
        log.warning("账号[%s] ⚠️ 设备号不是 16 位 Aha 数字号 (当前: %s), "
                    "领取可能返回误导性的 9074「参与用户太多」。"
                    "请用 GUI 导出时的原样内容, 不要手改。", acc["note"], dev or "(空)")

    exp = acc.get("expiresAt") or jwt_exp(acc.get("accessToken")) or 0
    now = int(time.time())
    if exp and exp - now < REFRESH_AHEAD and not dry:
        log.info("账号[%s] Trae 令牌临期, 先续期...", acc["note"])
        rok, msg = trae_refresh(acc)
        log.info("账号[%s] 续期: %s", acc["note"], msg)
        res["refreshed"] = rok
        if not rok and exp <= now:
            res["ok"] = False
            res["msg"] = "令牌已过期且续期失败: %s" % msg
            return res

    ok, st, err = trae_status(acc)
    if err == "unauthorized" and not dry:
        rok, msg = trae_refresh(acc)
        log.info("账号[%s] 状态查询遇 1001, 续期: %s", acc["note"], msg)
        if rok:
            res["refreshed"] = True
            ok, st, err = trae_status(acc)
    if not ok:
        res["ok"] = False
        res["msg"] = "查领取状态失败: %s" % err
        return res

    checked = bool(st.get("checked_in") or st.get("checkedIn")
                   or (st.get("data") or {}).get("checked_in"))
    if dry:
        total = trae_credits(acc)
        res["ok"] = True
        res["before"] = res["after"] = total
        res["msg"] = "[dry-run] 今日%s | 当前积分 %s" % (
            "已领取" if checked else "未领取", "—" if total is None else total)
        log.info("账号[%s] %s", acc["note"], res["msg"])
        return res

    before = trae_credits(acc)
    res["before"] = before
    if checked:
        res["ok"] = True
        res["after"] = before
        res["gained"] = 0
        res["msg"] = "今日已领取(幂等命中)"
        return res

    ok, cdata, err = None, None, "未知"
    for attempt in range(1, TRAE_CLAIM_RETRIES + 1):
        ok, cdata, err = trae_claim(acc)
        if err == "rate_limited":
            if attempt < TRAE_CLAIM_RETRIES:
                wait = 20 * attempt
                log.warning("账号[%s] 服务端限流(9074), %ds 后重试 (%d/%d)",
                            acc["note"], wait, attempt, TRAE_CLAIM_RETRIES)
                time.sleep(wait)
                ok2, st2, _ = trae_status(acc)
                if ok2 and (st2.get("checked_in") or st2.get("checkedIn")):
                    res["ok"] = True
                    res["msg"] = "今日已领取(重试前确认)"
                    res["after"] = trae_credits(acc)
                    res["gained"] = 0
                    return res
                continue
            res["ok"] = False
            res["msg"] = ("领取失败: 服务端限流(9074)。若反复出现, 大概率是设备号非 16 位 "
                          "Aha 号, 请回本机 GUI 重新登录 Trae 后重新导出。")
            return res
        if err == "unauthorized":
            rok, msg = trae_refresh(acc)
            log.info("账号[%s] 领取遇 1001, 续期: %s", acc["note"], msg)
            if rok:
                res["refreshed"] = True
                ok, cdata, err = trae_claim(acc)
                if ok or err not in ("unauthorized", "rate_limited"):
                    break
            res["ok"] = False
            res["msg"] = "领取失败: 认证失败, 请回本机 GUI 重新登录 Trae"
            return res
        break

    if not ok:
        res["ok"] = False
        res["msg"] = "领取失败: %s" % err
        return res

    after = trae_credits(acc)
    res["ok"] = True
    res["after"] = after
    res["gained"] = ((after - before) if (after is not None and before is not None) else None)
    res["msg"] = "今日已领取(幂等命中)" if (cdata or {}).get("already") else "领取成功"
    return res


# ============================ 分发 ============================
def checkin_account(acc, dry=False):
    try:
        if acc["product"] == "trae":
            res = checkin_trae(acc, dry)
        else:
            res = checkin_workbuddy(acc, dry)
    except Exception as e:
        res = {"ok": False, "msg": "异常: %s" % str(e)[:120], "before": None, "after": None,
               "gained": None, "refreshed": False, "skipped": False}
    if res.get("refreshed"):
        log.info("账号[%s] ⚠️ 令牌已刷新并轮换, 环境变量里的旧值已失效", acc["note"])
    return res


# ============================ 通知 ============================
def wxpusher_send(title, content):
    app_token = (os.environ.get(ENV_WXPUSHER_TOKEN) or "").strip()
    uid = (os.environ.get(ENV_WXPUSHER_UID) or "").strip()
    if not app_token or not uid:
        log.info("[通知] 未配置 WxPusher (需要 %s / %s), 跳过",
                 ENV_WXPUSHER_TOKEN, ENV_WXPUSHER_UID)
        return False
    try:
        payload = {"appToken": app_token, "uids": [uid], "topicIds": [],
                   "summary": title, "content": content.replace("\n", "<br>"),
                   "contentType": 1, "verifyPay": False}
        req = urllib.request.Request(
            WXPUSHER_API, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json;charset=utf-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            rj = json.loads(resp.read().decode("utf-8", "replace"))
        if rj.get("code") == 1000:
            log.info("[通知] WxPusher 发送成功")
            return True
        log.warning("[通知] WxPusher 返回异常: %s", rj.get("msg"))
        return False
    except Exception as e:
        log.warning("[通知] WxPusher 发送失败: %s", e)
        return False


def notify(title, content):
    """优先青龙内置推送 (notify / sendNotify), 兜底 WxPusher。"""
    # 1) 青龙标准模块 notify.py
    try:
        from notify import send as _send
        _send(title, content)
        log.info("[通知] 已通过青龙内置 notify 推送")
        return True
    except Exception:
        pass
    try:
        from notify import send_notify as _sn
        _sn(title, content)
        log.info("[通知] 已通过青龙内置 notify.send_notify 推送")
        return True
    except Exception:
        pass
    # 2) 青龙 sendNotify 模块
    try:
        from sendNotify import sendNotify as _SN
        try:
            _SN().send(title, content)
        except Exception:
            _SN.send(title, content)
        log.info("[通知] 已通过青龙内置 sendNotify 推送")
        return True
    except Exception:
        pass
    # 3) 兜底
    return wxpusher_send(title, content)


# ============================ 环境变量回写 (可选) ============================
def _ql_conf():
    base, token = "", ""
    for n in ENV_QL_BASE:
        if (os.environ.get(n) or "").strip():
            base = os.environ[n].strip()
            break
    for n in ENV_QL_TOKEN:
        if (os.environ.get(n) or "").strip():
            token = os.environ[n].strip()
            break
    return base.rstrip("/"), token


def ql_update_env(name, value):
    """把新的账号行写回青龙环境变量 (令牌轮换后保持长期可用)。"""
    base, token = _ql_conf()
    if not base or not token:
        log.info("[回写] 未配置 QL_BASE_URL/QL_TOKEN, 跳过环境变量回写 "
                 "(配好后可长期免维护; 否则刷新后请回 GUI 重新导出)")
        return False
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    s, b, raw = http_request("GET", "%s/api/envs?searchValue=%s" %
                             (base, urllib.parse.quote(name)), headers)
    if s != 200 or not b:
        log.warning("[回写] 查询环境变量失败 HTTP %s %s", s, one_line(raw))
        return False
    items = b.get("data") or []
    if isinstance(items, dict):
        items = items.get("data") or []
    env_id = next((it.get("id") for it in items if it.get("name") == name), None)
    if env_id is None:
        log.warning("[回写] 环境变量 %s 不存在, 请先在面板里创建", name)
        return False
    s2, b2, raw2 = http_request(
        "PUT", "%s/api/envs" % base, headers,
        {"id": env_id, "name": name, "value": value, "remarks": "WorkBuddy+Trae 自动签到回写"})
    if s2 == 200 and (b2 or {}).get("code") in (0, 200, None):
        log.info("[回写] 已更新环境变量 %s (%d 行)", name, len(value.splitlines()))
        return True
    log.warning("[回写] 更新环境变量失败 HTTP %s %s", s2, one_line(raw2))
    return False


# ============================ 自检 ============================
def selftest():
    print("== WorkBuddy + Trae 青龙版 自检 ==")
    print("脚本目录 :", SCRIPT_DIR)
    accounts, src = load_accounts()
    print("账号来源 :", src or "(未找到)")
    if not accounts:
        print("❌ 未解析到任何账号。请在青龙环境变量配置 %s, 或用 --file 指定本地文件。"
              % ENV_UNIFIED)
        return 2
    print("账号数量 : %d" % len(accounts))
    for a in accounts:
        exp = a.get("expiresAt") or jwt_exp(a.get("accessToken")) or 0
        exp_s = datetime.fromtimestamp(exp).strftime("%Y-%m-%d %H:%M") if exp else "未知"
        print("  - %-22s id=%s" % (account_label(a), a["id"][:20]))
        print("      accessToken=%s  refreshToken=%s  expiresAt=%s  domain=%s  deviceId=%s"
              % (mask_token(a["accessToken"]), mask_token(a["refreshToken"]), exp_s,
                 a.get("domain") or "-", a.get("deviceId") or "-"))
    print("\n-- 接口连通性 --")
    ok_all = True
    for region in REGIONS:
        conf = wb_region_conf(region)
        s, b, _ = http_request(
            "POST", "%s%s/auth/state?platform=%s" % (conf["auth_base"], WB_PLUGIN_PREFIX,
                                                     conf["platform"]),
            {"Content-Type": "application/json", "Accept": "application/json",
             "X-Domain": conf["domain"], "User-Agent": WB_UA,
             "X-No-Authorization": "true", "X-No-User-Id": "true",
             "X-No-Enterprise-Id": "true", "X-No-Department-Info": "true"},
            "{}")
        good = bool(((b or {}).get("data") or {}).get("state"))
        ok_all &= good
        print("WorkBuddy[%s] state : HTTP %s %s" % (REGION_NAMES[region], s, "OK" if good else "失败"))
    s, b, raw = http_request("POST", "%s%s/checkin-activity-status" % (
        WB_REGIONS["cn"]["api_base"], WB_METER_PREFIX),
        _wb_headers({"accessToken": "", "id": "", "region": "cn"}), "{}")
    print("WorkBuddy 计费域直连 : HTTP %s (401/403 也算连通)" % s)
    s, b, raw = http_request("POST", TRAE_CN["api_base"] + "/trae/api/v2/ug/checkin_credits/status",
                             {"Content-Type": "application/json", "User-Agent": TRAE_UA}, "{}")
    print("Trae 接口直连        : HTTP %s (1001/404 也算连通)" % s)
    base, token = _ql_conf()
    print("青龙回写配置         : %s" % ("已配置 " + base if base and token
                                          else "未配置 (刷新后需手动回写)"))
    print("自检完成。")
    return 0 if ok_all else 1


# ============================ main ============================
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()

    dry = "--dry-run" in argv
    no_notify = "--no-notify" in argv
    force_update_env = "--update-env" in argv
    only, explicit_file = "", ""
    for i, a in enumerate(argv):
        if a == "--only" and i + 1 < len(argv):
            only = argv[i + 1].strip().lower()
        elif a.startswith("--only="):
            only = a.split("=", 1)[1].strip().lower()
        elif a in ("--file", "-f") and i + 1 < len(argv):
            explicit_file = argv[i + 1]
        elif a.startswith("--file="):
            explicit_file = a.split("=", 1)[1]

    accounts, src = load_accounts(explicit_file)
    if not accounts:
        log.error("未解析到任何账号: 请在青龙环境变量配置 %s (每行一个账号), "
                  "或用 --file 指定本地导出文件。", ENV_UNIFIED)
        return 2

    if only in ("wb", "workbuddy"):
        accounts = [a for a in accounts if a["product"] == "workbuddy"]
    elif only == "trae":
        accounts = [a for a in accounts if a["product"] == "trae"]
    if not accounts:
        log.error("按 --only %s 过滤后没有账号", only)
        return 2

    log.info("账号来源: %s | 共 %d 个账号%s", src, len(accounts),
             " [dry-run]" if dry else "")
    results, changed = [], False
    for acc in accounts:
        label = account_label(acc)
        exp = acc.get("expiresAt") or jwt_exp(acc.get("accessToken")) or 0
        if exp:
            left = exp - int(time.time())
            log.info("账号[%s] 令牌剩余 %s", label,
                     "已过期" if left <= 0 else "%d 天 %d 时" % (left // 86400, left % 86400 // 3600))
        res = checkin_account(acc, dry)
        changed = changed or bool(res.get("refreshed"))
        if res.get("ok") is True:
            log.info("账号[%s] ✅ %s", label, res["msg"])
        elif res.get("ok") is False:
            log.error("账号[%s] ❌ %s", label, res["msg"])
        else:
            log.warning("账号[%s] ⏭ %s", label, res["msg"])
        results.append((acc, res))

    # ---- 令牌轮换 -> 回写环境变量 (只在配置了 QL API 时生效) ----
    # 注意: 带 --only 过滤时**不能回写** —— 那样会把被过滤掉的账号从环境变量里抹掉。
    env_written = None
    if not dry and (changed or force_update_env):
        var = src[5:-1] if src.startswith("<env:") else ENV_UNIFIED
        if only:
            log.warning("检测到令牌轮换, 但本次使用了 --only 过滤, 为避免覆盖其它账号, "
                        "已跳过环境变量回写 (请不带 --only 再跑一次)")
            env_written = False
        else:
            log.info("%s: 回写环境变量 %s ...",
                     "令牌已轮换" if changed else "--update-env", var)
            env_written = ql_update_env(var, "\n".join(build_line(a) for a, _ in results))

    # ---- 汇总 ----
    ok_n = sum(1 for _, r in results if r.get("ok") is True and not r.get("skipped"))
    fail_n = sum(1 for _, r in results if r.get("ok") is False)
    skip_n = sum(1 for _, r in results if r.get("skipped"))
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    if dry:
        title = "WorkBuddy+Trae 签到 [dry-run]"
    elif fail_n == 0:
        title = "WorkBuddy+Trae 签到 全部成功 (%d/%d)" % (ok_n, len(results))
    else:
        title = "WorkBuddy+Trae 签到 %d成功 %d失败" % (ok_n, fail_n)

    lines = ["📅 %s 每日签到 (共 %d 个账号)" % (date_str, len(results)), "─" * 30]
    for acc, r in results:
        lines.append("【%s】" % account_label(acc))
        icon = "✅" if r.get("ok") is True else ("❌" if r.get("ok") is False else "⏭")
        if r.get("skipped"):
            icon = "⏭"
        lines.append("  结果: %s %s" % (icon, r["msg"]))
        if r.get("ok") in (True, False) and not r.get("skipped") and not dry:
            before, after, gained = r.get("before"), r.get("after"), r.get("gained")
            lines.append("  总积分(%s): %s" % ("签到前→后" if before != after else "当前",
                                            "%s → %s" % (fmt(before), fmt(after))
                                            if before != after else fmt(after)))
            if gained is not None:
                lines.append("  本次获得: %s" % ("0 (今日已签到/无增量)" if gained == 0
                                              else "+%d" % gained))
        if r.get("refreshed"):
            lines.append("  令牌: 已自动续期 (新令牌已轮换)")
        if r.get("ok") is False:
            lines.append("  处理: 请回本机 GUI 重新登录该账号并重新导出给青龙")
    if changed:
        lines.append("─" * 30)
        if env_written:
            lines.append("ℹ️ 本次令牌已自动续期, 新令牌已回写青龙环境变量。")
        else:
            lines.append("⚠️ 本次令牌已自动续期并轮换, 但环境变量**未回写成功** —— "
                         "请回本机 GUI 重新导出, 否则下次运行会用到已失效的旧令牌。")
    content = "\n".join(lines)
    log.info("通知内容已生成 (%d 个账号: %d 成功 / %d 失败 / %d 跳过)",
             len(results), ok_n, fail_n, skip_n)

    if no_notify:
        log.info("已指定 --no-notify, 跳过推送")
    else:
        notify(title, content)

    if dry:
        return 0
    return 0 if fail_n == 0 else 1


def fmt(v):
    return "—" if v is None else str(v)


if __name__ == "__main__":
    sys.exit(main())
