from django.conf import settings
from django.http import Http404, HttpResponseForbidden
from .modules import request_modules, active, selection


class PrivatePages:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = request_modules.set(selection())
        try:
            response = self.get_response(request)
        finally:
            request_modules.reset(token)
        response["Cache-Control"] = ("private, max-age=31536000, immutable"
                                     if getattr(response, "static_ui", False) else "private, no-store")
        response["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self' 'unsafe-inline'; form-action 'self'; "
            "script-src 'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; img-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'"
        )
        if request.path == "/voice/assets/c2e03f26/speech.js" and response.status_code == 200:
            response["Content-Security-Policy"] = "default-src 'none'; script-src 'wasm-unsafe-eval'; connect-src 'self'"
        return response

    def process_view(self, request, view, args, kwargs):
        if request.user.is_authenticated and request.user.username != "owner":
            return HttpResponseForbidden()
        current = active()
        if request.path_info.startswith("/voice/") and "delivery" not in current:
            raise Http404
        for package, prefix, _ in settings.MODULE_CATALOG:
            if request.resolver_match.namespace.split(":")[0] == prefix and package not in current:
                raise Http404
