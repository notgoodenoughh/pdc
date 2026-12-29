from django.http import HttpResponseForbidden


class PrivatePages:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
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
