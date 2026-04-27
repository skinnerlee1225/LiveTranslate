"""
LiveTranslate - 翻譯引擎 v3
使用 Argos Translate 本地翻譯（快速，~200ms）
不再依賴 Ollama，翻譯零延遲
"""
import time
import re

# OpenCC 簡體→繁體後處理
try:
    import opencc
    _S2TW = opencc.OpenCC("s2tw")
    _RE_ZHI_FIX = re.compile(
        r"(?<![零一二三四五六七八九十百千萬幾兩這那每各\d])隻(?![眼耳手腳腿])"
    )

    def _s2tw(text):
        result = _S2TW.convert(text)
        return _RE_ZHI_FIX.sub("只", result)
except ImportError:
    def _s2tw(text):
        return text

_initialized = False
_engine_name = "Argos Translate"


def init_translator() -> bool:
    """初始化 Argos Translate，下載所需語言包"""
    global _initialized
    if _initialized:
        return True

    try:
        import argostranslate.package
        import argostranslate.translate

        print("[翻譯] 正在初始化 Argos Translate...")

        # 更新語言包索引
        argostranslate.package.update_package_index()
        available = argostranslate.package.get_available_packages()
        installed = argostranslate.package.get_installed_packages()
        installed_pairs = {(p.from_code, p.to_code) for p in installed}

        # 需要的語言包：EN→ZH, VI→EN（越南文先翻英文再翻中文）
        needed = [("en", "zh"), ("vi", "en")]
        for from_code, to_code in needed:
            if (from_code, to_code) not in installed_pairs:
                pkg = next(
                    (p for p in available
                     if p.from_code == from_code and p.to_code == to_code),
                    None,
                )
                if pkg:
                    print(f"[翻譯] 下載語言包: {from_code} → {to_code}...")
                    argostranslate.package.install_from_path(pkg.download())
                    print(f"[翻譯] ✓ {from_code} → {to_code} 完成")
                else:
                    print(f"[翻譯] ⚠ 找不到 {from_code} → {to_code} 語言包")

        _initialized = True
        print("[翻譯] ✓ Argos Translate 就緒")
        return True
    except Exception as e:
        print(f"[翻譯] ✗ 初始化失敗: {e}")
        return False


def get_engine_name() -> str:
    return _engine_name


def translate_stream(
    text: str,
    on_token=None,
    source_lang: str = "en",
    is_interim: bool = False,
    **kwargs,
) -> str:
    """
    使用 Argos Translate 翻譯（~100-300ms）
    保留 on_token 介面相容性：翻譯完成後呼叫一次
    """
    if not text or not text.strip():
        return ""

    if source_lang == "zh":
        return text  # 已經是中文，不需翻譯

    import argostranslate.translate

    t0 = time.time()

    try:
        if source_lang == "vi":
            # 越南文 → 英文 → 中文（兩段翻譯）
            en_text = argostranslate.translate.translate(text, "vi", "en")
            result = argostranslate.translate.translate(en_text, "en", "zh")
        else:
            # 英文（或其他）→ 中文
            try:
                result = argostranslate.translate.translate(text, source_lang, "zh")
            except Exception:
                # 不支援的語言，嘗試先轉英文
                en_text = argostranslate.translate.translate(text, source_lang, "en")
                result = argostranslate.translate.translate(en_text, "en", "zh")

        # 簡體 → 繁體（台灣用語）
        result = _s2tw(result)

        elapsed = (time.time() - t0) * 1000
        print(f"[翻譯] {elapsed:.0f}ms | {source_lang}→zh | {text[:40]} → {result[:40]}")

        if on_token:
            on_token(result)

        return result

    except Exception as e:
        print(f"[翻譯錯誤] {e}")
        return f"[翻譯失敗] {text}"


def translate(text: str, source_lang: str = "en") -> str:
    """非 streaming 版本"""
    return translate_stream(text, on_token=None, source_lang=source_lang)
