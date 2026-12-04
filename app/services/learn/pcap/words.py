# app/services/learn/pcap/words.py
#
# Built-in word lists for recipe "values": {"words": "first_names"} picks
# one at random every try. All made up or common. Domains use the
# reserved .example top-level domain, so no real company is named.

from __future__ import annotations

WORDS: dict[str, tuple[str, ...]] = {
    "first_names": ("alex", "ana", "ben", "carlos", "chen", "dana", "eli", "fatima", "grace", "hiro", "ivan",
                    "jada", "kai", "lena", "maria", "nadia", "omar", "priya", "quinn", "rosa", "sam", "tomas",
                    "uma", "victor", "wei", "yuki", "zara"),
    "last_names": ("adams", "baker", "chavez", "diaz", "evans", "fischer", "garcia", "hughes", "ivanova", "jones",
                   "kim", "lopez", "moreno", "nguyen", "olsen", "patel", "reyes", "smith", "tanaka", "walker"),
    "usernames": ("admin", "alopez", "bsmith", "cdiaz", "dkim", "egarcia", "fpatel", "gnguyen", "hreyes",
                  "jwalker", "kmoreno", "operator", "rtanaka", "service", "support", "tadams", "webmaster"),
    "passwords": ("Summer2026!", "Password1", "letmein", "qwerty123", "Winter2025", "dragon99", "sunshine1",
                  "Welcome1!", "football12", "monkey123", "changeme", "P@ssw0rd", "trustno1", "iloveyou2",
                  "baseball7", "hunter22", "shadow88", "master2026"),
    "domains": ("intranet.northwind.example", "mail.northwind.example", "portal.contoso.example",
                "news.daily.example", "shop.gadgets.example", "cdn.static.example", "api.weather.example",
                "files.share.example", "login.cloudapp.example", "updates.software.example",
                "www.library.example", "video.stream.example", "games.arcade.example", "time.clock.example"),
    "hostnames": ("ws-101", "ws-102", "ws-207", "laptop-14", "lab-pc-03", "lab-pc-11", "front-desk",
                  "printer-2", "nas-01", "kiosk-4", "camera-07", "thermostat", "dev-box", "media-pc"),
    "paths": ("/", "/index.html", "/login", "/admin", "/about", "/images/logo.png", "/api/v1/status",
              "/news/today", "/shop/cart", "/files/report.pdf", "/search?q=router", "/account/settings"),
    "user_agents": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
        "curl/8.5.0",
        "python-requests/2.32.3",
        "Wget/1.21.4",
    ),
    "web_servers": ("Apache/2.4.58 (Ubuntu)", "nginx/1.24.0", "Microsoft-IIS/10.0", "lighttpd/1.4.73",
                    "Caddy"),
    "words": ("apple", "anchor", "bridge", "candle", "castle", "comet", "falcon", "forest", "garden", "harbor",
              "island", "lantern", "maple", "meadow", "orbit", "pepper", "planet", "river", "rocket", "silver",
              "thunder", "tiger", "violet", "willow", "zebra"),
}
