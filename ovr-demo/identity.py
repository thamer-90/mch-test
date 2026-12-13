from typing import Protocol

class IdentityProvider(Protocol):
    def verify(self,password:str,stored:str)->bool: ...

COMMON=set("12345678 123456789 1234567890 11111111 00000000 password password1 password123 qwerty123 qwertyui letmein123 welcome123 administrator iloveyou".split())
def password_ok(value,user,email):
    return isinstance(value,str) and 8<=len(value)<=128 and value.casefold() not in COMMON|{(user or "").casefold(),(email or "").casefold()}
