"""Direct public HTTPS transport. No proxies, no implicit redirects."""
import http.client, ipaddress, socket, urllib.parse, urllib.request

def public_url(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username is not None or p.password is not None or p.port not in (None,443):
        raise ValueError('Only public HTTPS port 443 without credentials is allowed')
    if p.hostname.lower()=='localhost' or p.hostname.lower().endswith(('.local','.internal','.test')):
        raise ValueError('Local hostname blocked')
    return p

def public_ip(value):
    ip=ipaddress.ip_address(value)
    return ip.is_global and not ip.is_multicast and not ip.is_reserved and not ip.is_loopback and not ip.is_link_local and not (isinstance(ip,ipaddress.IPv6Address) and (ip.ipv4_mapped is not None or ip.sixtofour is not None or ip.teredo is not None or ip in ipaddress.ip_network('64:ff9b::/96') or ip in ipaddress.ip_network('64:ff9b:1::/48')))

def connect_public(address,timeout=socket._GLOBAL_DEFAULT_TIMEOUT,source_address=None):
    host,port=address
    if port!=443: raise ValueError('Only HTTPS port 443 allowed')
    rows=socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)
    if not rows or any(not public_ip(r[4][0]) for r in rows): raise ValueError('Non-public destination blocked')
    last=None
    for family,kind,proto,_,sockaddr in rows:
        sock=socket.socket(family,kind,proto)
        try:
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT: sock.settimeout(timeout)
            if source_address: sock.bind(source_address)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            last=exc; sock.close()
        except BaseException:
            sock.close(); raise
    raise last or OSError('No public destination reachable')

class PublicConnection(http.client.HTTPSConnection):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._create_connection=connect_public

class PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self,req):
        public_url(req.full_url)
        return self.do_open(PublicConnection,req,context=self._context)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class NoHTTP(urllib.request.HTTPHandler):
    def http_open(self,req): raise ValueError('Plain HTTP blocked')

def opener(context=None):
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),NoHTTP(),PublicHTTPSHandler(context=context))
