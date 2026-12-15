p = 'app/src/main/java/com/tapdrop/MainActivity.kt'
s = open(p, encoding='utf-8').read()

def rep(old, new):
    global s
    if s.count(old) != 1:
        raise SystemExit('PATCH FAILED at: ' + old)
    s = s.replace(old, new)

# Contacts have no real file behind them, so copy what they stream into the cache and send that
rep('contentResolver.openFileDescriptor(u, "r")!!', 'sendable(u)')

# The open button follows whether there is something to open
rep('private var open: Intent? = null', '''private var openBtn: View? = null
private var open: Intent? = null
  set(v) { field = v; openBtn?.visibility = if (v != null) View.VISIBLE else View.GONE }''')

# Tapping the file no longer opens it
rep('open?.let { try { startActivity(it) } catch (e: Exception) { say("No app can open this") } }', '')

rep('card.addView(picture); card.addView(label)', '''card.addView(picture); card.addView(label)
val opener = OpenIcon(this)
opener.visibility = View.GONE
opener.setOnClickListener { launchFrom(it) }
card.addView(opener, LinearLayout.LayoutParams(dp(48), dp(48)).apply { gravity = Gravity.END; topMargin = dp(8) })
openBtn = opener''')

rep('private fun viewer(u: Uri)', '''private fun sendable(u: Uri): ParcelFileDescriptor {
  try { contentResolver.openFileDescriptor(u, "r")?.let { return it } } catch (e: Exception) {}
  val copy = java.io.File.createTempFile("send", null, cacheDir)
  contentResolver.openInputStream(u)!!.use { i -> copy.outputStream().use { o -> i.copyTo(o) } }
  return ParcelFileDescriptor.open(copy, ParcelFileDescriptor.MODE_READ_ONLY)
}

// Square with an arrow leaving its top right corner
private inner class OpenIcon(c: Context) : View(c) {
  private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
  override fun onDraw(cv: Canvas) {
    val u = width / 48f
    paint.style = Paint.Style.FILL; paint.color = pal.pri
    cv.drawCircle(width / 2f, height / 2f, width / 2f, paint)
    paint.style = Paint.Style.STROKE; paint.color = pal.onPri
    paint.strokeWidth = 2.6f * u; paint.strokeCap = Paint.Cap.ROUND; paint.strokeJoin = Paint.Join.ROUND
    val line = Path()
    line.moveTo(22 * u, 16 * u); line.lineTo(16 * u, 16 * u); line.lineTo(16 * u, 32 * u)
    line.lineTo(32 * u, 32 * u); line.lineTo(32 * u, 26 * u)
    line.moveTo(27 * u, 15 * u); line.lineTo(33 * u, 15 * u); line.lineTo(33 * u, 21 * u)
    line.moveTo(33 * u, 15 * u); line.lineTo(23 * u, 25 * u)
    cv.drawPath(line, paint)
  }
}

// Ripple out of the button, then the opened app grows out of it
private fun launchFrom(v: View) {
  val target = open ?: return
  buzz()
  if (Build.VERSION.SDK_INT >= 33) {
    val at = IntArray(2); val base = IntArray(2)
    v.getLocationInWindow(at); root.getLocationInWindow(base)
    val shader = RuntimeShader("""
      uniform shader img; uniform float2 res; uniform float2 c; uniform float t; uniform float amp;
      half4 main(float2 p) {
        float2 d = p - c;
        float len = length(d);
        float x = len - t * max(res.x, res.y) * 1.3;
        float w = max(res.x, res.y) * 0.07;
        float env = exp(-(x * x) / (2.0 * w * w)) * (1.0 - t);
        half4 col = img.eval(p - d / max(len, 0.001) * env * amp);
        col.rgb += half3(0.2, 0.17, 0.3) * env * col.a;
        return col;
      }""")
    shader.setFloatUniform("res", root.width.toFloat(), root.height.toFloat())
    shader.setFloatUniform("c", at[0] - base[0] + v.width / 2f, at[1] - base[1] + v.height / 2f)
    shader.setFloatUniform("amp", dp(50).toFloat())
    android.animation.ValueAnimator.ofFloat(0f, 1f).apply {
      duration = 650
      addUpdateListener {
        shader.setFloatUniform("t", it.animatedValue as Float)
        root.setRenderEffect(RenderEffect.createRuntimeShaderEffect(shader, "img"))
      }
      addListener(object : android.animation.AnimatorListenerAdapter() {
        override fun onAnimationEnd(a: android.animation.Animator) { root.setRenderEffect(null) }
      })
      start()
    }
  }
  v.postDelayed({
    try {
      val grow = android.app.ActivityOptions.makeClipRevealAnimation(v, 0, 0, v.width, v.height)
      startActivity(target, grow.toBundle())
    } catch (e: Exception) { say("No app can open this") }
  }, 220)
}

private fun viewer(u: Uri)''')

s = s.replace('Tap it to open', 'Press the arrow button to open').replace('Tap to open', 'Press the arrow to open')
open(p, 'w', encoding='utf-8').write(s)
print('open button patch applied')
