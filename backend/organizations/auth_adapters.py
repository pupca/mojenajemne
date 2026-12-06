"""Google login on top of the invite-only accounts.

Nobody can create an account through allauth. Google only signs in a user who already
exists (created by an administrator or an invitation) and whose e-mail Google reports as
verified. The first such login links the Google account to the user; later logins match
the linked account directly. Every failure goes back to the SPA login page with a code.
"""

from urllib.parse import urlencode

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialApp
from allauth.socialaccount.providers.google.views import oauth2_callback, oauth2_login
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.urls import path


def login_error(code: str) -> ImmediateHttpResponse:
    return ImmediateHttpResponse(HttpResponseRedirect("/?" + urlencode({"chyba": code})))


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request) -> bool:
        return False

    def add_message(self, *args, **kwargs) -> None:
        # The SPA shows its own state; queued Django messages would never be shown and pile up.
        pass


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin) -> bool:
        return False

    def pre_social_login(self, request, sociallogin) -> None:
        from .suspension import locked_out

        if sociallogin.is_existing:
            if not sociallogin.user.is_active:
                raise login_error("neaktivni")
            if locked_out(sociallogin.user):
                raise login_error("pozastaveno")
            return
        verified = {
            address.email.strip().lower()
            for address in sociallogin.email_addresses
            if address.verified and address.email
        }
        if not verified:
            raise login_error("neovereny-email")
        match_email = Q()
        for email in verified:
            match_email |= Q(email__iexact=email)
        matches = list(get_user_model().objects.filter(match_email, is_active=True)[:2])
        if len(matches) != 1:
            # No invited user with this address (or an ambiguous one): no new account.
            raise login_error("bez-pozvanky")
        if locked_out(matches[0]):
            raise login_error("pozastaveno")
        sociallogin.connect(request, matches[0])

    def on_authentication_error(
        self, request, provider, error=None, exception=None, extra_context=None
    ) -> None:
        raise login_error("google")


def _guard(view, *, post_only: bool):
    def wrapped(request, *args, **kwargs):
        if post_only and request.method != "POST":
            return HttpResponseRedirect("/")
        try:
            return view(request, *args, **kwargs)
        except SocialApp.DoesNotExist:
            return login_error("google-vypnuto").response

    return wrapped


# allauth's Google redirect and callback, guarded for the SPA: without a configured client
# they send the user back to the login page with a message instead of a server error, and a
# plain GET of the login URL returns to the SPA instead of allauth's own confirmation page.
google_urlpatterns = [
    path("google/login/", _guard(oauth2_login, post_only=True), name="google_login"),
    path(
        "google/login/callback/", _guard(oauth2_callback, post_only=False), name="google_callback"
    ),
]
