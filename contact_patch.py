import re
main = 'app/src/main/java/com/tapdrop/MainActivity.kt'
tok = 'app/src/main/java/com/tapdrop/TokenService.kt'
man = 'app/src/main/AndroidManifest.xml'
files = {p: open(p, encoding='utf-8').read() for p in (main, tok, man)}

def rep(path, old, new):
    s = files[path]
    if s.count(old) != 1:
        raise SystemExit('PATCH FAILED at: ' + old[:80])
    files[path] = s.replace(old, new)

# ---- Phone side: when nothing is being shared, answer NFC taps with the owner's contact card (only if switched on and unlocked)
rep(tok, 'val t = token ?: return no', '''val card = token == null
            val t = token ?: ""
            if (card) {
              val sp = getSharedPreferences("tapshare", MODE_PRIVATE)
              val locked = (getSystemService(KEYGUARD_SERVICE) as android.app.KeyguardManager).isDeviceLocked
              if (!sp.getBoolean("sharecard", false) || sp.getString("vcard", "").isNullOrEmpty() || locked) return no
            }''')
rep(tok, 'return if (tagMode) ok else t.toByteArray() + ok', 'return if (tagMode) ok else if (card) no else t.toByteArray() + ok')
s = files[tok]
s, n = re.subn(r'val msg = NdefMessage\(arrayOf\(NdefRecord\.createUri\("tapshare://t/\$t"\),\s*NdefRecord\.createApplicationRecord\("com\.tapdrop"\)\)\)\.toByteArray\(\)',
  '''val msg = (if (card) NdefMessage(arrayOf(NdefRecord.createMime("text/x-vcard",
                  getSharedPreferences("tapshare", MODE_PRIVATE).getString("vcard", "")!!.toByteArray())))
                else NdefMessage(arrayOf(NdefRecord.createUri("tapshare://t/$t"), NdefRecord.createApplicationRecord("com.tapdrop")))).toByteArray()''', s)
if n != 1:
    raise SystemExit('PATCH FAILED at: ndef message')
files[tok] = s

# ---- Receiving side: open "Add contact" when a card arrives
s = files[man]
s, n = re.subn(r'(<data android:scheme="tapshare"/>\s*</intent-filter>)', r'''\1
                <intent-filter>
                  <action android:name="android.nfc.action.NDEF_DISCOVERED"/>
                  <category android:name="android.intent.category.DEFAULT"/>
                  <data android:mimeType="text/x-vcard"/>
                </intent-filter>''', s)
if n != 1:
    raise SystemExit('PATCH FAILED at: manifest')
files[man] = s

rep(main, 'if (i.action == NfcAdapter.ACTION_NDEF_DISCOVERED) {', '''if (i.action == NfcAdapter.ACTION_NDEF_DISCOVERED && i.type?.contains("vcard") == true) {
              try {
                val msgs = i.getParcelableArrayExtra(NfcAdapter.EXTRA_NDEF_MESSAGES)
                val text = String((msgs!![0] as android.nfc.NdefMessage).records[0].payload)
                fun field(k: String) = Regex("(?m)^$k[^:\\\\r\\\\n]*:(.*)$").find(text)?.groupValues?.get(1)?.trim() ?: ""
                startActivity(Intent(android.provider.ContactsContract.Intents.Insert.ACTION).apply {
                  type = android.provider.ContactsContract.RawContacts.CONTENT_TYPE
                  putExtra(android.provider.ContactsContract.Intents.Insert.NAME, field("FN"))
                  putExtra(android.provider.ContactsContract.Intents.Insert.PHONE, field("TEL"))
                  putExtra(android.provider.ContactsContract.Intents.Insert.EMAIL, field("EMAIL"))
                })
              } catch (x: Exception) { say("Couldn't read that contact") }
              return
            }
            if (i.action == NfcAdapter.ACTION_NDEF_DISCOVERED) {''')

# ---- Settings: switch and editor for my card
rep(main, 'private fun fileName(u: Uri): String {', '''private fun cardSummary(): String {
              val n = prefs.getString("cardname", "") ?: ""
              return if (n.isBlank()) "Not set up yet" else n
            }

            private fun editCard() {
              val form = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(24), dp(8), dp(24), 0) }
              fun field(hint: String, key: String, type: Int) = EditText(this).apply {
                this.hint = hint; inputType = type; setText(prefs.getString(key, "")); form.addView(this)
              }
              val name = field("Name", "cardname", android.text.InputType.TYPE_TEXT_FLAG_CAP_WORDS)
              val phone = field("Phone number", "cardphone", android.text.InputType.TYPE_CLASS_PHONE)
              val mail = field("Email (optional)", "cardmail", android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS)
              android.app.AlertDialog.Builder(this).setTitle("My contact card").setView(form)
                .setPositiveButton("Save") { _, _ ->
                  fun clean(e: EditText) = e.text.toString().trim().replace("\\n", " ")
                  val vcard = "BEGIN:VCARD\\r\\nVERSION:3.0\\r\\nFN:" + clean(name) + "\\r\\nN:;" + clean(name) + ";;;\\r\\n" +
                    (if (clean(phone).isNotEmpty()) "TEL;TYPE=CELL:" + clean(phone) + "\\r\\n" else "") +
                    (if (clean(mail).isNotEmpty()) "EMAIL:" + clean(mail) + "\\r\\n" else "") + "END:VCARD\\r\\n"
                  prefs.edit().putString("cardname", clean(name)).putString("cardphone", clean(phone))
                    .putString("cardmail", clean(mail)).putString("vcard", if (clean(name).isEmpty()) "" else vcard).apply()
                  renderSettings()
                }.setNegativeButton("Cancel", null).show()
            }

            private fun fileName(u: Uri): String {''')
rep(main, 'section("About",', '''section("My contact card",
              toggle("Share my contact on tap", "When this phone is unlocked and TapShare isn't sharing, tapping gives them your card", "sharecard", false),
              row("Edit my card", cardSummary(), null) { editCard() })
            section("About",''')

for p, s in files.items():
    open(p, 'w', encoding='utf-8').write(s)
print('contact patch applied')
