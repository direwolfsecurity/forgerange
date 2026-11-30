# Find a password in a packet capture

You are seat **{seat}**. Someone at your seat ({seat_ip}) logged in to an internal web site, and a
sensor saved the traffic in `capture.pcap`. The site uses HTTP Basic authentication.

## What to find

1. The name of the web server, and its address.
2. The username and password that were used.
3. The access code the site showed after the login. Submit it as your flag.

## Steps

:::step 1
1. Open `capture.pcap` in Wireshark.
2. In the filter bar, type `dns` and press Enter. Look at the names that were looked up.
   One of them is the internal site. Note its address from the answer.
3. Change the filter to `http.authorization` and press Enter.
4. Click the packet, open **Hypertext Transfer Protocol**, then **Authorization**.
   Wireshark shows the username and password under **Credentials**.
5. Right-click the packet and choose **Follow > TCP Stream** to read the page that came back.
:::
:::step 2
1. Open `capture.pcap` in Wireshark.
2. Use a display filter to find the DNS lookup for the internal site.
3. Use a display filter to find the HTTP request that carries an `Authorization` header,
   and decode it. Basic authentication is only base64.
4. Follow the TCP stream to read the page that came back.
:::
:::step 3-4
Find the internal site, the login, and what the site showed after it.
Wireshark's display filters and **Follow TCP Stream** will help.
:::
:::step 5
Someone logged in to something. Find out who, to what, and what they saw.
:::

## Why it matters

Basic authentication sends the password with every request, encoded but not encrypted.
Anyone who can see the traffic can read it. That is why sites use HTTPS.
