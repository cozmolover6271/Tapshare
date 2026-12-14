# Adds Wi-Fi (LAN) support to TapShare so phones and PCs find each other and send directly.
# Runs AFTER patch.py. Nearby Connections (phone-to-phone) is not touched.

LAN_KT = r'''package com.tapdrop

import android.content.Context
import android.net.wifi.WifiManager
import org.json.JSONObject
import java.io.*
import java.net.*
import java.util.concurrent.ConcurrentHashMap
import kotlin.concurrent.thread

class LanPeer(val id: String, val name: String, val kind: String, val ip: String, val port: Int, val seen: Long)

class Limited(private val s: InputStream, private var left: Long) : InputStream() {
  override fun read(): Int {
    if (left <= 0) return -1
    val r = s.read()
    if (r >= 0) left--
    return r
  }
  override fun read(b: ByteArray, off: Int, len: Int): Int {
    if (left <= 0) return -1
    val r = s.read(b, off, minOf(len.toLong(), left).toInt())
    if (r > 0) left -= r
    return r
  }
  fun drain() { val b = ByteArray(65536); while (read(b, 0, b.size) >= 0) {} }
}

// Finds TapShare PCs on the Wi-Fi (UDP beacons), announces this phone, and receives files over a small HTTP server.
class Lan(
  private val ctx: Context,
  private val id: String,
  private val name: String,
  private val changed: () -> Unit,
  private val incoming: (String, String, Boolean, Long, InputStream) -> Unit
) {
  val peers = ConcurrentHashMap<String, LanPeer>()
  @Volatile private var run = false
  private var server: ServerSocket? = null
  private var rx: DatagramSocket? = null
  private var mlock: WifiManager.MulticastLock? = null

  fun start() {
    if (run) return
    run = true
    try {
      val wm = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
      mlock = wm.createMulticastLock("tapshare").apply { setReferenceCounted(false); acquire() }
    } catch (e: Exception) {}
    val ss = ServerSocket(0)
    server = ss
    thread(isDaemon = true) {
      while (run) {
        val c = try { ss.accept() } catch (e: Exception) { break }
        thread(isDaemon = true) { serve(c) }
      }
    }
    thread(isDaemon = true) {
      val sock = try {
        DatagramSocket(null as SocketAddress?).apply { reuseAddress = true; bind(InetSocketAddress(DPORT)); soTimeout = 2000 }
      } catch (e: Exception) { null } ?: return@thread
      rx = sock
      while (run) {
        var dirty = false
        try {
          val pk = DatagramPacket(ByteArray(2048), 2048)
          sock.receive(pk)
          val m = JSONObject(String(pk.data, 0, pk.length))
          val pid = m.optString("id")
          if (m.optString("app") == "tapshare" && pid.isNotEmpty() && pid != id) {
            val ip = pk.address.hostAddress ?: ""
            val port = m.getInt("port")
            val old = peers[pid]
            peers[pid] = LanPeer(pid, m.optString("name", "Device"), m.optString("kind", "pc"), ip, port, System.currentTimeMillis())
            if (old == null || old.ip != ip || old.port != port) dirty = true
          }
        } catch (e: SocketTimeoutException) {
        } catch (e: Exception) {
          if (!run) break
        }
        val cut = System.currentTimeMillis() - 7000
        if (peers.entries.removeIf { it.value.seen < cut }) dirty = true
        if (dirty) changed()
      }
    }
    thread(isDaemon = true) {
      val tx = try { DatagramSocket().apply { broadcast = true } } catch (e: Exception) { return@thread }
      val msg = JSONObject().put("app", "tapshare").put("id", id).put("name", name)
        .put("port", ss.localPort).put("kind", "phone").toString().toByteArray()
      while (run) {
        for (a in targets()) try { tx.send(DatagramPacket(msg, msg.size, a, DPORT)) } catch (e: Exception) {}
        try { Thread.sleep(2000) } catch (e: InterruptedException) { break }
      }
      tx.close()
    }
  }

  fun stop() {
    run = false
    try { server?.close() } catch (e: Exception) {}
    try { rx?.close() } catch (e: Exception) {}
    try { mlock?.let { if (it.isHeld) it.release() } } catch (e: Exception) {}
    server = null; rx = null; mlock = null
    peers.clear()
  }

  @Suppress("DEPRECATION")
  private fun targets(): List<InetAddress> {
    val l = ArrayList<InetAddress>()
    try { l.add(InetAddress.getByName("255.255.255.255")) } catch (e: Exception) {}
    try {
      val d = (ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager).dhcpInfo
      if (d != null && d.netmask != 0) {
        val b = (d.ipAddress and d.netmask) or d.netmask.inv()
        l.add(InetAddress.getByAddress(byteArrayOf(b.toByte(), (b shr 8).toByte(), (b shr 16).toByte(), (b shr 24).toByte())))
      }
    } catch (e: Exception) {}
    return l
  }

  private fun line(i: InputStream): String? {
    val sb = StringBuilder()
    while (sb.length < 8192) {
      val b = i.read()
      if (b < 0) return if (sb.isEmpty()) null else sb.toString()
      if (b == 10) return sb.toString().trimEnd('\r')
      sb.append(b.toChar())
    }
    return null
  }

  private fun reply(o: OutputStream, code: Int, text: String) {
    val b = text.toByteArray()
    o.write(("HTTP/1.1 $code " + (if (code == 200) "OK" else "Error") +
      "\r\nContent-Type: text/plain\r\nContent-Length: ${b.size}\r\nConnection: close\r\n\r\n").toByteArray())
    o.write(b); o.flush()
  }

  private fun serve(c: Socket) {
    try {
      c.soTimeout = 30000; c.tcpNoDelay = true
      val ins = BufferedInputStream(c.getInputStream(), 1 shl 16)
      val out = c.getOutputStream()
      val first = line(ins) ?: return
      val parts = first.split(' ')
      var len = 0L
      while (true) {
        val h = line(ins) ?: break
        if (h.isEmpty()) break
        val i = h.indexOf(':')
        if (i > 0 && h.substring(0, i).equals("content-length", true)) len = h.substring(i + 1).trim().toLongOrNull() ?: 0L
      }
      if (parts.size < 2 || parts[0] != "POST" || !parts[1].startsWith("/inbox")) { reply(out, 404, "No"); return }
      val q = HashMap<String, String>()
      for (kv in parts[1].substringAfter('?', "").split('&')) {
        val k = kv.substringBefore('=')
        if (k.isNotEmpty()) q[URLDecoder.decode(k, "UTF-8")] = URLDecoder.decode(kv.substringAfter('=', ""), "UTF-8")
      }
      val body = Limited(ins, len)
      try {
        incoming(q["name"] ?: "file", q["type"] ?: "application/octet-stream", !q["text"].isNullOrEmpty(), len, body)
        body.drain()
        reply(out, 200, "ok")
      } catch (x: Exception) {
        try { reply(out, 500, x.message ?: "failed") } catch (e: Exception) {}
      }
    } catch (e: Exception) {
    } finally {
      try { c.close() } catch (e: Exception) {}
    }
  }

  companion object {
    const val DPORT = 8766

    // Streams straight from the source to the socket in 256 KB chunks. Nothing is held in memory.
    fun post(p: LanPeer, name: String, mime: String, text: Boolean, size: Long, src: InputStream) {
      var len = size
      var data: ByteArray? = null
      if (len < 0) { data = src.readBytes(); len = data.size.toLong() }
      val s = Socket()
      try {
        s.tcpNoDelay = true; s.sendBufferSize = 1 shl 20
        s.connect(InetSocketAddress(p.ip, p.port), 5000)
        s.soTimeout = 60000
        val out = BufferedOutputStream(s.getOutputStream(), 1 shl 18)
        val qs = "name=" + URLEncoder.encode(name, "UTF-8") + "&type=" + URLEncoder.encode(mime, "UTF-8") + (if (text) "&text=1" else "")
        var writeErr: IOException? = null
        try {
          out.write(("POST /inbox?$qs HTTP/1.1\r\nHost: ${p.ip}:${p.port}\r\nContent-Type: application/octet-stream\r\n" +
            "Content-Length: $len\r\nConnection: close\r\n\r\n").toByteArray())
          if (data != null) out.write(data) else {
            val buf = ByteArray(1 shl 18)
            while (true) {
              val n = src.read(buf)
              if (n < 0) break
              out.write(buf, 0, n)
            }
          }
          out.flush()
        } catch (e: IOException) { writeErr = e }
        val br = BufferedReader(InputStreamReader(s.getInputStream()))
        val status = try { br.readLine() } catch (e: IOException) { null }
        if (status == null) throw (writeErr ?: IOException("No answer"))
        if (!status.contains(" 200")) {
          var msg: String? = null
          try { while (true) { val h = br.readLine() ?: break; if (h.isEmpty()) { msg = br.readLine(); break } } } catch (e: IOException) {}
          throw IOException(msg ?: status)
        }
      } finally {
        try { s.close() } catch (e: Exception) {}
      }
    }
  }
}
'''

ACTIVITY_KT = r'''private var lan: Lan? = null
private var lanPeer: String? = null

private fun lanStart() {
  if (lan != null) return
  val l = Lan(this, "p-$uid", Build.MODEL, {
    runOnUiThread {
      val lp = lanPeer
      if (lp != null && lan?.peers?.containsKey(lp) != true) lanPeer = null
      if (wireless) showPeers()
    }
  }, { name, mime, text, _, body -> lanIncoming(name, mime, text, body) })
  lan = l
  try { l.start() } catch (e: Exception) { lan = null }
}

private fun lanStop() { lan?.stop(); lan = null; lanPeer = null }

private fun fileSize(u: Uri): Long {
  try {
    contentResolver.query(u, null, null, null, null)?.use {
      if (it.moveToFirst()) {
        val i = it.getColumnIndex(OpenableColumns.SIZE)
        if (i >= 0 && !it.isNull(i)) return it.getLong(i)
      }
    }
  } catch (e: Exception) {}
  return -1L
}

// PCs found on the Wi-Fi sit in the same row as nearby phones.
private fun lanPeersRow() {
  val l = lan ?: return
  for (p in l.peers.values.filter { it.kind != "phone" }.sortedBy { it.name }) {
    val chosen = p.id == lanPeer
    val item = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
      setOnClickListener { lanPeer = p.id; showPeers(); say("Ready to send to ${p.name}. Swipe up on the box") }
    }
    item.addView(TextView(this).apply {
      text = "\uD83D\uDCBB"; textSize = 28f; gravity = Gravity.CENTER
      background = GradientDrawable().apply {
        shape = GradientDrawable.OVAL; setColor(if (chosen) pal.priC else pal.schh)
        if (chosen) setStroke(dp(3), pal.pri)
      }
    }, LinearLayout.LayoutParams(dp(68), dp(68)))
    item.addView(role(TextView(this).apply {
      text = if (chosen) "${p.name} \u2713" else p.name; textSize = 12f; gravity = Gravity.CENTER
      maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
    }, "label"))
    peers.addView(item, LinearLayout.LayoutParams(dp(96), -2))
  }
}

private fun lanSend(p: LanPeer) {
  if (sending) return
  val u = file
  val words = input.text.toString()
  if (u == null && words.isBlank()) return say("Choose a file or type a message first")
  sending = true
  say("Sending to ${p.name}\u2026")
  rings.go(2)
  if (u == null) show(null, words) else label.text = listOf(fileName(u), words).filter { it.isNotBlank() }.joinToString("\n")
  card.animate().scaleX(1.05f).scaleY(1.05f).setDuration(250).start()
  Thread {
    try {
      if (u != null) {
        val nm = fileName(u); val mm = contentResolver.getType(u) ?: "application/octet-stream"; val sz = fileSize(u)
        contentResolver.openInputStream(u)!!.use { Lan.post(p, nm, mm, false, sz, it) }
      }
      if (words.isNotBlank()) {
        val b = words.toByteArray()
        Lan.post(p, "message.txt", "text/plain", true, b.size.toLong(), java.io.ByteArrayInputStream(b))
      }
      runOnUiThread { warpOut("lan") }
    } catch (x: Exception) {
      runOnUiThread {
        sending = false; rings.go(0)
        card.animate().scaleX(1f).scaleY(1f).setDuration(200).start()
        say("Couldn't send: ${x.message}")
      }
    }
  }.start()
}

// Runs on the server thread: the body is copied straight to Downloads in 256 KB chunks.
private fun lanIncoming(name: String, mime: String, text: Boolean, body: java.io.InputStream) {
  val safe = name.substringAfterLast('/').substringAfterLast('\\').ifBlank { "file" }
  if (text) {
    val words = String(body.readBytes()).take(5000)
    runOnUiThread { lanArrive(safe, mime, words, null) }
    return
  }
  val values = ContentValues().apply {
    put(MediaStore.Downloads.DISPLAY_NAME, safe)
    put(MediaStore.Downloads.MIME_TYPE, mime)
  }
  val out = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: throw java.io.IOException("Can't save")
  try {
    contentResolver.openOutputStream(out)!!.use { o -> body.copyTo(o, 1 shl 18) }
  } catch (x: Exception) {
    try { contentResolver.delete(out, null, null) } catch (e: Exception) {}
    throw x
  }
  runOnUiThread { lanArrive(safe, mime, "", out) }
}

private fun lanArrive(name: String, mime: String, words: String, saved: Uri?) {
  val image = if (saved != null && mime.startsWith("image/")) saved else null
  var w = words
  if (saved != null && image == null) w = name + "\n" + w
  val vcf = saved != null && (name.endsWith(".vcf", true) || mime.contains("vcard"))
  contact = if (vcf) saved else null
  if (!resumed && saved != null && prefs.getBoolean("notify", true)) notifyReceived()
  warpIn(image, w.trim(), saved != null)
}

'''

def read(path):
    return open(path, encoding='utf-8').read()

# ---- 1. manifest: sockets + broadcast reception
mp = 'app/src/main/AndroidManifest.xml'
m = read(mp)
a = '<uses-permission android:name="android.permission.NFC"/>'
if m.count(a) != 1:
    raise SystemExit('PATCH FAILED at: manifest')
m = m.replace(a, a + '\n  <uses-permission android:name="android.permission.INTERNET"/>'
                   '\n  <uses-permission android:name="android.permission.CHANGE_WIFI_MULTICAST_STATE"/>')
open(mp, 'w', encoding='utf-8').write(m)

# ---- 2. new Kotlin file
open('app/src/main/java/com/tapdrop/Lan.kt', 'w', encoding='utf-8').write(LAN_KT)

# ---- 3. wire it into the Flow mode screen
p = 'app/src/main/java/com/tapdrop/MainActivity.kt'
s = read(p)

def rep(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit('PATCH FAILED at: ' + old)
    s = s.replace(old, new)

# helper functions + PCs in the device row (showPeers keeps its name, so every existing call still works)
rep('private fun showPeers() {',
    ACTIVITY_KT + 'private fun showPeers() { showPeersBase(); lanPeersRow() }\n\nprivate fun showPeersBase() {')

# start and stop with Flow mode
rep('if (w) startWireless() else say("Ready")',
    'if (w) { lanStart(); startWireless() } else { lanStop(); say("Ready") }')
rep('handler.removeCallbacksAndMessages(null)', 'handler.removeCallbacksAndMessages(null)\n lan?.stop()')

# swipe up sends to the chosen PC if one is picked, otherwise over Nearby as before
rep('val e = peer ?: return say("Connect to a phone first")',
    '''val lp = lanPeer?.let { lan?.peers?.get(it) }
if (lp != null) { lanSend(lp); return }
val e = peer ?: return say("Connect to a phone first")''')

# tapping a phone goes back to Nearby
rep('say("Connecting to ${pretty(air[e])}\u2026")',
    '''if (force) { lanPeer = null; showPeers() }
say("Connecting to ${pretty(air[e])}\u2026")''')

# Disconnect also lets go of a chosen PC
rep('if (old == null) say("Not connected") else {',
    'if (lanPeer != null) { lanPeer = null; showPeers(); say("Disconnected") } else if (old == null) say("Not connected") else {')

open(p, 'w', encoding='utf-8').write(s)
print('LAN patch applied')
