"""Lazy Authentication for Codex"""

import webbrowser

from openai_codex import Codex


class AuthCodex:
    _authenticate_message_shown = False

    def authenticate(self):
        with Codex() as codex:
            if codex.account().account is not None:
                if not self._authenticate_message_shown:
                    print("Already Authenticated")
                    self._authenticate_message_shown = True
            else:
                login = codex.login_chatgpt()
                webbrowser.open(login.auth_url)
                print(login.wait().success)

    def logout(self):
        with Codex() as codex:
            if codex.account().account is not None:
                codex.logout()

    def models(self):
        with Codex() as codex:
            response = codex.models()
            models = response.data
            return {
                model.display_name: model.id for model in models if not model.hidden
            }
