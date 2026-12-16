"""AI note crisping integration (Vertex AI, Google Gemini API, OpenAI, and local fallback)."""

from __future__ import annotations

import asyncio
import html
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel

from app.config import settings

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "live.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "zoho.com",
}

TYPO_FIXES = [
    (r"\bintegreation\b", "integration"),
    (r"\bparallely\b", "alongside"),
    (r"\bin\s+house\b", "in-house"),
    (r"\brecieve\b", "receive"),
    (r"\bseperate\b", "separate"),
    (r"\boccured\b", "occurred"),
    (r"\bdefinately\b", "definitely"),
    (r"\bbuisness\b", "business"),
    (r"\bteh\b", "the"),
    (r"\buntill\b", "until"),
    (r"\bmanagment\b", "management"),
    (r"\bdevelopement\b", "development"),
    (r"\bexperiance\b", "experience"),
    (r"\bcustmer\b", "customer"),
    (r"\bplatfrom\b", "platform"),
    (r"\bavailble\b", "available"),
    (r"\benviroment\b", "environment"),
    (r"\btechonology\b", "technology"),
    (r"\bsoluton\b", "solution"),
    (r"\bconferance\b", "conference"),
    (r"\brefference\b", "reference"),
    (r"\bknowlege\b", "knowledge"),
    (r"\bsucess\b", "success"),
    (r"\bimmediatly\b", "immediately"),
    (r"\bautomaticaly\b", "automatically"),
    (r"\bcollabration\b", "collaboration"),
    (r"\bpersnalized\b", "personalized"),
    (r"\brequried\b", "required"),
    (r"\bintrested\b", "interested"),
    (r"\bintrest\b", "interest"),
    (r"\boppurtunity\b", "opportunity"),
    (r"\bcommunicaton\b", "communication"),
    (r"\barchitechture\b", "architecture"),
    (r"\bimplmentation\b", "implementation"),
    (r"\bperformence\b", "performance"),
    (r"\bscalabilty\b", "scalability"),
    (r"\befficency\b", "efficiency"),
    (r"\bparteners\b", "partners"),
    (r"\bpartener\b", "partner"),
    (r"\bcapabilties\b", "capabilities"),
    (r"\bcapabilty\b", "capability"),
    (r"\bprodcution\b", "production"),
    (r"\bdeployement\b", "deployment"),
    (r"\bsummery\b", "summary"),
    (r"\breccomend\b", "recommend"),
    (r"\btommorow\b", "tomorrow"),
    (r"\bmesage\b", "message"),
    (r"\bdisscuss\b", "discuss"),
    (r"\bdiscus\b", "discuss"),
    (r"\bfollw\b", "follow"),
    (r"\bregardig\b", "regarding"),
    (r"\bregardin\b", "regarding"),
    (r"\bindia\b", "India"),
    (r"\bair\s+gapped\b", "air-gapped"),
    (r"\benterprises\s+customers\b", "enterprise customers"),
]


class _MetaExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.title_parts: list[str] = []
        self.description = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = True
        elif t == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            if name in {"description", "og:description"} or prop == "og:description":
                content = attr_map.get("content", "").strip()
                if content and not self.description:
                    self.description = content

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)


SKIP_RESEARCH_DOMAINS = {"example.com", "example.org", "example.net", "test.com", "localhost"}
_COMPANY_RESEARCH_CACHE: dict[tuple[str, str], dict[str, str]] = {}


def _extract_domain(company: str, email: str) -> str:
    comp = (company or "").strip().lower()
    if "." in comp and " " not in comp and len(comp) >= 4:
        return comp.removeprefix("https://").removeprefix("http://").split("/")[0]
    if "@" in (email or ""):
        dom = email.strip().lower().split("@", 1)[1]
        if dom and dom not in FREE_EMAIL_DOMAINS:
            return dom
    return ""


async def _fetch_website_meta(client: httpx.AsyncClient, domain: str, comp_name: str) -> dict[str, str] | None:
    if not domain or domain in SKIP_RESEARCH_DOMAINS:
        return None
    try:
        resp = await client.get(f"https://{domain}", timeout=1.2)
        if resp.status_code < 400 and "text/html" in resp.headers.get("content-type", ""):
            parser = _MetaExtractor()
            parser.feed(resp.text[:50000])
            parser.close()
            desc = re.sub(r"\s+", " ", html.unescape(parser.description)).strip()
            if desc and len(desc) >= 25 and " " in desc:
                snippet = desc[:177].rsplit(" ", 1)[0].rstrip(",;:") + "..." if len(desc) > 180 else desc
                return {"company": comp_name or domain, "domain": domain, "summary": snippet, "source": f"https://{domain}"}
    except Exception:
        pass
    return None


async def _fetch_wiki_summary(client: httpx.AsyncClient, query_name: str, domain: str, comp_name: str) -> dict[str, str] | None:
    if not query_name or domain in SKIP_RESEARCH_DOMAINS:
        return None
    try:
        resp = await client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(query_name)}", timeout=1.2)
        if resp.status_code == 200:
            data = resp.json()
            extract = (data.get("extract") or "").strip()
            if extract and data.get("type") != "disambiguation":
                first_sentence = re.split(r"(?<=[.!?])\s+", extract)[0].strip()
                if len(first_sentence) > 180:
                    first_sentence = first_sentence[:177].rsplit(" ", 1)[0].rstrip(",;:") + "..."
                return {"company": comp_name or query_name, "domain": domain, "summary": first_sentence, "source": "wikipedia"}
    except Exception:
        pass
    return None


async def _fetch_ddg_summary(client: httpx.AsyncClient, query_name: str, domain: str, comp_name: str) -> dict[str, str] | None:
    if not query_name or domain in SKIP_RESEARCH_DOMAINS:
        return None
    try:
        resp = await client.get(
            f"https://api.duckduckgo.com/?q={quote(query_name)}&format=json&no_html=1&skip_disambig=1",
            timeout=1.2,
        )
        if resp.status_code == 200:
            data = resp.json()
            abstract = (data.get("AbstractText") or "").strip()
            if abstract:
                first_sentence = re.split(r"(?<=[.!?])\s+", abstract)[0].strip()
                if len(first_sentence) > 180:
                    first_sentence = first_sentence[:177].rsplit(" ", 1)[0].rstrip(",;:") + "..."
                return {"company": comp_name or query_name, "domain": domain, "summary": first_sentence, "source": "duckduckgo"}
    except Exception:
        pass
    return None


async def research_company_profile(company: str = "", email: str = "") -> dict[str, str]:
    """Fetch verified sector/service summary concurrently with a tight 1.2s cap and in-memory cache."""
    comp_name = (company or "").strip()
    domain = _extract_domain(comp_name, email)
    if not comp_name and not domain:
        return {"company": "", "domain": "", "summary": "", "source": "none"}
    if domain in SKIP_RESEARCH_DOMAINS and not comp_name:
        return {"company": "", "domain": domain, "summary": "", "source": "none"}

    cache_key = (comp_name.lower(), domain.lower())
    if cache_key in _COMPANY_RESEARCH_CACHE:
        return _COMPANY_RESEARCH_CACHE[cache_key]

    query_name = comp_name or ("" if domain in SKIP_RESEARCH_DOMAINS else domain.split(".")[0])
    result = {"company": comp_name, "domain": domain, "summary": "", "source": "none"}

    try:
        async with httpx.AsyncClient(follow_redirects=True, headers={"User-Agent": "VHMailer/1.0"}) as client:
            candidates = await asyncio.wait_for(
                asyncio.gather(
                    _fetch_website_meta(client, domain, comp_name),
                    _fetch_wiki_summary(client, query_name, domain, comp_name),
                    _fetch_ddg_summary(client, query_name, domain, comp_name),
                    return_exceptions=True,
                ),
                timeout=1.4,
            )
        for item in candidates:
            if isinstance(item, dict) and item.get("summary"):
                result = item
                break
    except Exception:
        pass

    if result.get("summary"):
        _COMPANY_RESEARCH_CACHE[cache_key] = result
    return result


def _autocorrect_typos(text: str) -> str:
    for pattern, repl in TYPO_FIXES:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    return text


def _enforce_line_limit(text: str, max_words: int = 60, max_chars: int = 520, max_lines: int = 6) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][:max_lines]
    joined = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if not joined:
        return ""

    words = joined.split()
    if len(words) > max_words:
        # Prefer trimming at the last complete sentence within max_words
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", joined) if s.strip()]
        kept: list[str] = []
        running_words = 0
        for sent in sentences:
            w_count = len(sent.split())
            if running_words + w_count <= max_words:
                kept.append(sent)
                running_words += w_count
            else:
                break
        if kept:
            joined = " ".join(kept)
        else:
            joined = " ".join(words[:max_words]).rstrip(",;:-")
            if not joined.endswith((".", "!", "?")):
                joined += "."

    if len(joined) <= max_chars:
        return joined
    clipped = joined[: max_chars - 3].rsplit(" ", 1)[0].rstrip(",;:-")
    if not clipped.endswith((".", "!", "?")):
        clipped += "."
    return clipped


class AIOverrides(BaseModel):
    """Optional runtime overrides from the UI settings modal."""

    ai_provider: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    vertex_project_id: str | None = None
    vertex_location: str | None = None
    vertex_model: str | None = None
    vertex_api_key: str | None = None
    vertex_access_token: str | None = None
    openai_api_key: str | None = None
    openai_model: str | None = None


def resolve_ai_provider(overrides: AIOverrides | None = None) -> tuple[str, dict[str, str]]:
    ov = overrides or AIOverrides()
    gemini_key = (ov.gemini_api_key or settings.gemini_api_key or "").strip()
    gemini_model = (ov.gemini_model or settings.gemini_model or "gemini-3.5-flash-lite").strip()
    vertex_project = (ov.vertex_project_id or settings.vertex_project_id or "").strip()
    vertex_location = (ov.vertex_location or settings.vertex_location or "us-central1").strip()
    vertex_model = (ov.vertex_model or settings.vertex_model or "gemini-3.5-flash-lite").strip()
    vertex_api_key = (ov.vertex_api_key or settings.vertex_api_key or "").strip()
    vertex_token = (ov.vertex_access_token or settings.vertex_access_token or "").strip()
    openai_key = (ov.openai_api_key or settings.openai_api_key or "").strip()
    openai_model = (ov.openai_model or settings.openai_model or "gpt-4o-mini").strip()

    cfg = {
        "gemini_api_key": gemini_key,
        "gemini_model": gemini_model,
        "vertex_project_id": vertex_project,
        "vertex_location": vertex_location,
        "vertex_model": vertex_model,
        "vertex_api_key": vertex_api_key,
        "vertex_access_token": vertex_token,
        "openai_api_key": openai_key,
        "openai_model": openai_model,
    }

    requested = (ov.ai_provider or settings.ai_provider or "auto").strip().lower()
    if requested == "auto":
        if (vertex_project and vertex_token) or vertex_api_key:
            return "vertex", cfg
        if gemini_key:
            return "gemini", cfg
        if openai_key:
            return "openai", cfg
        return "local", cfg

    return requested, cfg


DEFAULT_VH_SERVICES_CONTEXT = (
    "VirtualizingHumans.ai builds and secures role-based AI agents (through our SABER platform, "
    "agent red teaming, runtime security, AI observability, and Non-Human Identity security) "
    "as well as fully managed cybersecurity services."
)


def _build_prompt(
    raw_note: str,
    firstname: str = "",
    company: str = "",
    event_name: str = "GITEX Summit in Dubai",
    company_summary: str = "",
    include_company_addon: bool = True,
    preceding_context: str = "",
    following_context: str = "",
) -> str:
    context_parts = []
    if firstname.strip():
        context_parts.append(f"Recipient first name: {firstname.strip()}")
    if company.strip():
        context_parts.append(f"Recipient company: {company.strip()}")
    if company_summary.strip() and include_company_addon:
        context_parts.append(f"Verified company sector/services info: {company_summary.strip()}")
    context_line = " | ".join(context_parts) if context_parts else "Recipient details: not specified"

    prev_text = re.sub(r"\s+", " ", preceding_context or "").strip()[:500]
    next_text = re.sub(r"\s+", " ", following_context or "").strip()[:500] or DEFAULT_VH_SERVICES_CONTEXT
    surrounding_context = (
        "Surrounding email context (understand this flow and do NOT repeat it):\n"
        f"- Previous paragraph right before this note: {prev_text or 'Thank you for visiting our stall at GITEX Dubai and connecting with us.'}\n"
        f"- Following paragraph / VirtualizingHumans.ai services: {next_text}\n"
    )

    addon_rule = (
        "- Connect the recipient's company and its services/focus (from verified company info, high-certainty knowledge, "
        "or the rough notes) directly with VirtualizingHumans.ai by adding a crisp sentence explaining that we provide "
        "services aligned with their company and how VirtualizingHumans.ai helps them. Do NOT invent unsupported facts.\n"
        if include_company_addon
        else ""
    )

    return (
        "You are assisting VirtualizingHumans.ai (virtualizinghumans.ai) with personalized follow-up emails "
        f"after meeting prospects at the {event_name}.\n"
        "Rewrite the manager's rough internal meeting notes below into a crisp, warm paragraph that flows seamlessly "
        "after the previous paragraph and bridges smoothly into the following paragraph.\n"
        "Rules:\n"
        "- Understand the previous paragraph context so you continue naturally without repeating its greeting or opening.\n"
        "- Auto-correct ALL spelling mistakes, typos, and shorthand cleanly.\n"
        "- Convert ALL third-person phrasing ('he is from...', 'she wants...', 'their team...', 'his partners...') into direct second-person ('you', 'your', 'your team', 'your partners').\n"
        "- Diplomatically reframe any blunt internal critiques (for example, turn 'their in-house AI is not mature' into 'enhancing your current AI capabilities' — never include negative remarks about the recipient's company).\n"
        f"{addon_rule}"
        "- Do NOT invent facts, numbers, or commitments that are not in the rough notes or verified company info.\n"
        "- Do NOT include greetings like 'Dear ...' or sign-offs like 'Best regards'.\n"
        "- Keep the final output strictly within 50 to 60 words (about 3 sentences / 4 to 5 lines). Even if the rough note is only 1 short line, expand thoughtfully around the discussion and VirtualizingHumans.ai alignment to reach ~50–60 words without inventing unsupported claims.\n"
        "- Output ONLY the final rewritten text, with no quotes or markdown.\n\n"
        f"{surrounding_context}\n"
        f"{context_line}\n"
        f"Rough conference notes:\n{raw_note.strip()}"
    )


def _local_fallback_crisp(
    raw_note: str,
    event_name: str = "GITEX Summit in Dubai",
    company: str = "",
    company_summary: str = "",
    include_company_addon: bool = True,
    preceding_context: str = "",
) -> str:
    """Clean, spell-corrected 2nd-person diplomatic condenser when no external LLM API key is configured."""
    text = re.sub(r"[\r\n]+", " ", raw_note.strip())
    text = re.sub(r"^[\-\*\•\d\.\)\s]+", "", text)
    text = re.sub(
        r"^It was a pleasure speaking with you at the [^—\-]+[—\-]\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"^(?:yeah|hey|so|ok|okay)[,\s]+", "", text, flags=re.IGNORECASE)
    if not text:
        return ""

    text = _autocorrect_typos(text)

    # Expand acronyms and conference shorthand
    replacements = [
        (r"\bVirtualizing\s+Humans\.AI\b", "Virtualizing Humans"),
        (r"\bodoo\b", "Odoo"),
        (r"\bcrm\b", "CRM"),
        (r"\bsaber\b", "SABER"),
        (r"\s*@\s*", " at "),
        (r"\bw/\s*", "with "),
        (r"\babt\b", "about"),
        (r"\beng\b", "English"),
        (r"\barabic\b", "Arabic"),
        (r"\b(\d+)\s*m\b", r"\1-minute"),
        (r"\s*&\s*", " and "),
        (r"\s*\+\s*", " and "),
        (r"\.{2,}", ", "),
        (r"\s+-\s+", " — "),
        (r"\bgitex\b", "GITEX"),
        (r"\bdubai\b", "Dubai"),
        (r"\buae\b", "UAE"),
        (r"(?<!\.)\bai\b", "AI"),
        (r"\bapi\b", "API"),
        (r"\bpoc\b", "POC"),
        (r"\bhr\b", "HR"),
        (r"\bsdk\b", "SDK"),
        (r"\bvirtualizing humans\b", "Virtualizing Humans"),
    ]
    for pattern, repl in replacements:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)

    # Reframe blunt internal remarks diplomatically before pronoun conversion
    diplomatic_patterns = [
        (
            r"(?:their|his|her|your)\s+in-house\s+AI\s+is\s+(?:not\s+(?:as\s+)?mature|weak|limited)",
            "enhancing your current AI capabilities",
        ),
        (r"\bis\s+not\s+(?:as\s+)?mature\b", "can be further strengthened"),
        (r"\band\s+that\s+we\s+can\s+solve\s+for\s+it\b", "which our team can help deliver"),
    ]
    for pattern, repl in diplomatic_patterns:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)

    # Convert 3rd-person manager notes into direct 2nd-person email phrasing
    perspective_patterns = [
        (r"(?:he|she)\s+is\s+from\s+([^,.;]+)", r"your work at \1"),
        (r"(?:he|she)\s+wants\s+us\s+to\s+do\s+", "exploring "),
        (r"(?:he|she)\s+wants\s+us\s+to\s+", "exploring how we can "),
        (r"(?:he|she)\s+wants\s+", "your interest in "),
        (r"(?:he|she)\s+needs\s+", "leveraging "),
        (r"\bneed\s+(?=Virtualizing Humans)", "leveraging the "),
        (r"(?:he|she)\s+asked\s+", "your questions around "),
        (r"(?:he|she)\s+liked\s+", "your feedback on "),
        (r"\b(?:his|her|their)\b", "your"),
        (r"\b(?:he|she)\b", "you"),
    ]
    for pattern, repl in perspective_patterns:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)

    # Clean spacing & punctuation
    text = re.sub(r"\s+([,;:.!?])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;-.")
    if not text:
        return ""

    # Polish common conference openings into a smooth sentence
    text = re.sub(
        r"^(?:met|talked|spoke)\s+(?:with\s+\w+\s+)?at\s+(?:the\s+)?gitex(?:\s+global|\s+summit)?(?:\s+dubai)?(?:\s+(?:booth|near|hall\s*\d+))?",
        f"It was great connecting with you at the {event_name}",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^interested\s+in\s+",
        "It was great hearing about your interest in ",
        text,
        flags=re.IGNORECASE,
    )

    if not text.endswith((".", "!", "?")):
        text += "."

    prev_has_gitex = bool(re.search(r"gitex|stall|booth|visiting|stopping by", preceding_context or "", re.IGNORECASE))
    lowered = text.lower()
    if "gitex" not in lowered and "dubai" not in lowered and "summit" not in lowered:
        lead_body = text[0].lower() + text[1:] if len(text) > 1 else text.lower()
        if prev_has_gitex:
            text = f"Following up on our conversation regarding {lead_body}"
        else:
            text = f"It was a pleasure speaking with you at the {event_name} regarding {lead_body}"
    else:
        text = text[0].upper() + text[1:] if len(text) > 1 else text.upper()

    if include_company_addon:
        comp_label = company.strip() or "your organization"
        addon = ""
        if company_summary.strip():
            snippet = company_summary.strip().rstrip(".")
            if len(snippet) > 95:
                snippet = snippet[:92].rsplit(" ", 1)[0].rstrip(",;:")
            addon = (
                f" With {comp_label}'s focus on {snippet}, VirtualizingHumans.ai can provide aligned services "
                "to support and scale your workflows."
            )
        elif company.strip():
            addon = (
                f" VirtualizingHumans.ai provides tailored services aligned with {comp_label}'s goals "
                "to help your team."
            )

        if addon:
            addon_words = len(addon.split())
            if len((text + addon).split()) <= 60:
                text = text + addon
            elif company_summary.strip() or prev_has_gitex:
                # Preserve the VirtualizingHumans.ai alignment sentence within the 60-word cap
                budget = max(12, 60 - addon_words)
                trimmed = " ".join(text.split()[:budget]).rstrip(",;:-.") + "."
                text = trimmed + addon

    return _enforce_line_limit(text, max_words=60, max_chars=520, max_lines=6)


def _gemini_generation_config(model: str) -> dict[str, Any]:
    return {"temperature": 0.3, "maxOutputTokens": 600}


async def _call_gemini(prompt: str, cfg: dict[str, str]) -> str:
    api_key = cfg["gemini_api_key"]
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not configured.")
    requested_model = cfg["gemini_model"]
    candidates = [requested_model]
    if requested_model != "gemini-3.5-flash-lite":
        candidates.append("gemini-3.5-flash-lite")

    resp: httpx.Response | None = None
    async with httpx.AsyncClient() as client:
        for model in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": _gemini_generation_config(model),
            }
            resp = await client.post(url, json=payload, timeout=25.0)
            if resp.status_code != 404:
                break

    assert resp is not None
    if resp.status_code >= 400:
        raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text}")
    data = resp.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    if not text:
        raise RuntimeError("Gemini returned an empty response.")
    return text.strip('"\' ')


async def _call_vertex(prompt: str, cfg: dict[str, str]) -> str:
    model = cfg["vertex_model"]
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": _gemini_generation_config(model),
    }
    headers: dict[str, str] = {"Content-Type": "application/json"}

    if cfg["vertex_project_id"] and cfg["vertex_access_token"]:
        location = cfg["vertex_location"] or "us-central1"
        project = cfg["vertex_project_id"]
        url = (
            f"https://{location}-aiplatform.googleapis.com/v1/projects/{project}"
            f"/locations/{location}/publishers/google/models/{model}:generateContent"
        )
        headers["Authorization"] = f"Bearer {cfg['vertex_access_token']}"
    elif cfg["vertex_api_key"]:
        url = (
            f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}"
            f":generateContent?key={cfg['vertex_api_key']}"
        )
    else:
        raise ValueError(
            "Vertex AI credentials are incomplete. Provide VERTEX_PROJECT_ID + VERTEX_ACCESS_TOKEN "
            "or a Vertex AI Express VERTEX_API_KEY."
        )

    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=headers, json=payload, timeout=25.0)
    if resp.status_code >= 400:
        raise RuntimeError(f"Vertex AI error ({resp.status_code}): {resp.text}")
    data = resp.json()
    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    if not text:
        raise RuntimeError("Vertex AI returned an empty response.")
    return text.strip('"\' ')


async def _call_openai(prompt: str, cfg: dict[str, str]) -> str:
    api_key = cfg["openai_api_key"]
    if not api_key:
        raise ValueError("OPENAI_API_KEY is not configured.")
    payload = {
        "model": cfg["openai_model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 180,
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=25.0,
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"OpenAI API error ({resp.status_code}): {resp.text}")
    data = resp.json()
    text = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    if not text:
        raise RuntimeError("OpenAI returned an empty response.")
    return text.strip('"\' ')


async def crisp_conference_note(
    *,
    raw_note: str,
    firstname: str = "",
    company: str = "",
    email: str = "",
    event_name: str = "GITEX Summit in Dubai",
    include_company_addon: bool = True,
    preceding_context: str = "",
    following_context: str = "",
    overrides: AIOverrides | None = None,
) -> dict[str, Any]:
    """Rewrite a rough conference note into 4-5 crisp lines with optional company sector research."""
    if not raw_note or not raw_note.strip():
        return {"crisped_note": "", "provider_used": "none", "company_research": None, "needs_ai_key": False}

    company_research = (
        await research_company_profile(company=company, email=email)
        if include_company_addon and (company.strip() or email.strip())
        else {"company": company, "domain": "", "summary": "", "source": "none"}
    )
    company_summary = company_research.get("summary", "")

    provider, cfg = resolve_ai_provider(overrides)
    prompt = _build_prompt(
        _autocorrect_typos(raw_note),
        firstname=firstname,
        company=company,
        event_name=event_name,
        company_summary=company_summary,
        include_company_addon=include_company_addon,
        preceding_context=preceding_context,
        following_context=following_context,
    )

    if provider == "vertex":
        result = _enforce_line_limit(await _call_vertex(prompt, cfg))
        return {
            "crisped_note": result,
            "provider_used": "vertex",
            "needs_ai_key": False,
            "company_research": company_research,
        }
    if provider == "gemini":
        result = _enforce_line_limit(await _call_gemini(prompt, cfg))
        return {
            "crisped_note": result,
            "provider_used": "gemini",
            "needs_ai_key": False,
            "company_research": company_research,
        }
    if provider == "openai":
        result = _enforce_line_limit(await _call_openai(prompt, cfg))
        return {
            "crisped_note": result,
            "provider_used": "openai",
            "needs_ai_key": False,
            "company_research": company_research,
        }
    if provider == "local":
        result = _local_fallback_crisp(
            raw_note,
            event_name=event_name,
            company=company,
            company_summary=company_summary,
            include_company_addon=include_company_addon,
            preceding_context=preceding_context,
        )
        return {
            "crisped_note": result,
            "provider_used": "local_fallback",
            "needs_ai_key": True,
            "company_research": company_research,
        }

    raise ValueError(f"Unsupported AI provider: {provider}")


async def crisp_notes_batch(
    items: list[dict[str, Any]],
    *,
    event_name: str = "GITEX Summit in Dubai",
    include_company_addon: bool = True,
    preceding_context: str = "",
    following_context: str = "",
    overrides: AIOverrides | None = None,
) -> dict[str, Any]:
    """Crisp non-empty notes for multiple recipients concurrently."""
    sem = asyncio.Semaphore(5)
    results: list[dict[str, Any]] = []
    provider_used = "none"

    async def process_one(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal provider_used
        raw = str(item.get("note", "")).strip()
        row_index = item.get("row_index")
        if not raw:
            return {"row_index": row_index, "crisped_note": "", "skipped": True}
        async with sem:
            res = await crisp_conference_note(
                raw_note=raw,
                firstname=str(item.get("firstname", "")),
                company=str(item.get("company", "")),
                email=str(item.get("email", "")),
                event_name=event_name,
                include_company_addon=include_company_addon,
                preceding_context=preceding_context,
                following_context=following_context,
                overrides=overrides,
            )
            provider_used = res["provider_used"]
            return {
                "row_index": row_index,
                "crisped_note": res["crisped_note"],
                "company_research": res.get("company_research"),
                "skipped": False,
            }

    results = await asyncio.gather(*(process_one(it) for it in items))
    crisped_count = sum(1 for r in results if not r.get("skipped"))
    return {
        "provider_used": provider_used,
        "crisped_count": crisped_count,
        "results": results,
    }
