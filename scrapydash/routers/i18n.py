# coding: utf-8
"""
Internationalization API endpoints for ScrapyDash
"""

from typing import Dict, Any, List
from fastapi import APIRouter, Request, Response, Cookie, HTTPException
from fastapi.responses import JSONResponse

from ..i18n import get_i18n, get_locale_from_request, translate

router = APIRouter(prefix="/api/v1/i18n", tags=["Internationalization"])


@router.get("/languages")
async def get_supported_languages():
    """Get list of supported languages"""
    try:
        i18n = get_i18n()
        languages = i18n.get_language_choices()

        return {
            "status": "success",
            "data": {
                "languages": languages,
                "default_language": i18n.default_locale,
                "total_languages": len(languages)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get languages: {str(e)}")


@router.get("/locale")
async def get_current_locale(request: Request):
    """Get current user locale"""
    try:
        current_locale = get_locale_from_request(request)
        i18n = get_i18n()
        supported_languages = i18n.get_supported_languages()

        language_info = supported_languages.get(current_locale, {
            "code": current_locale,
            "name": current_locale.upper(),
            "english_name": current_locale.upper(),
            "native_name": current_locale.upper()
        })

        return {
            "status": "success",
            "data": {
                "current_locale": current_locale,
                "language_info": language_info
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get locale: {str(e)}")


@router.post("/locale/{locale_code}")
async def set_locale(locale_code: str, response: Response):
    """Set user locale via cookie"""
    try:
        i18n = get_i18n()

        if locale_code not in i18n.supported_locales:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported locale: {locale_code}. Supported: {i18n.supported_locales}"
            )

        # Set locale cookie (expires in 1 year)
        response.set_cookie(
            key="locale",
            value=locale_code,
            max_age=365 * 24 * 60 * 60,  # 1 year
            httponly=False,  # Allow JavaScript access for dynamic updates
            secure=False,    # Set to True in production with HTTPS
            samesite="lax"
        )

        return {
            "status": "success",
            "message": f"Locale set to {locale_code}",
            "data": {
                "locale": locale_code,
                "language_info": i18n.get_supported_languages().get(locale_code, {})
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to set locale: {str(e)}")


@router.get("/translate")
async def translate_text(
    text: str,
    request: Request,
    target_locale: str = None
):
    """Translate text to current or specified locale"""
    try:
        if target_locale:
            i18n = get_i18n()
            if target_locale not in i18n.supported_locales:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported target locale: {target_locale}"
                )
            locale = target_locale
        else:
            locale = get_locale_from_request(request)

        translated_text = translate(text, locale)

        return {
            "status": "success",
            "data": {
                "original_text": text,
                "translated_text": translated_text,
                "target_locale": locale,
                "is_translated": translated_text != text
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to translate text: {str(e)}")


@router.post("/translate/batch")
async def translate_batch(
    texts: List[str],
    request: Request,
    target_locale: str = None
):
    """Translate multiple texts at once"""
    try:
        if target_locale:
            i18n = get_i18n()
            if target_locale not in i18n.supported_locales:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported target locale: {target_locale}"
                )
            locale = target_locale
        else:
            locale = get_locale_from_request(request)

        translations = {}
        for text in texts:
            translations[text] = translate(text, locale)

        return {
            "status": "success",
            "data": {
                "translations": translations,
                "target_locale": locale,
                "total_texts": len(texts)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to translate texts: {str(e)}")


@router.get("/health")
async def i18n_health_check():
    """Health check for i18n service"""
    try:
        i18n = get_i18n()

        return {
            "status": "success",
            "message": "I18n service is healthy",
            "data": {
                "service_status": "healthy",
                "default_locale": i18n.default_locale,
                "supported_locales": i18n.supported_locales,
                "total_languages": len(i18n.supported_locales),
                "translations_directory": str(i18n.translations_dir)
            }
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"I18n service health check failed: {str(e)}",
            "data": {"service_status": "unhealthy"}
        }