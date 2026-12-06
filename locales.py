from html import escape
import json
import os
from urllib.parse import urlsplit

KEYS = """title description headline accent intro help link paste format video audio
consent convert ad ready download q1 a1 q2 a2 q3 a3 terms language busy done paste_error
invalid unavailable capacity timeout failed""".split()

LANGUAGES = {
    'vi': ('Tiếng Việt', 'vi', 'Chuyển YouTube sang MP4 hoặc MP3 miễn phí|Chuyển video và Shorts YouTube được phép tải xuống sang MP4 hoặc MP3.|Chuyển liên kết YouTube|thành video hoặc âm thanh.|Dán liên kết và chọn định dạng.|Trợ giúp|Liên kết YouTube|Dán|Định dạng tệp|Video|Âm thanh|Tôi được phép tải và chuyển đổi video này.|Chuyển đổi|Quảng cáo|Tệp đã sẵn sàng|Tải xuống|Có thể dùng liên kết nào?|Hỗ trợ video và Shorts YouTube. Video tối đa 10 phút, tệp tối đa 120 MB.|MP4 và MP3 khác nhau thế nào?|MP4 chứa hình ảnh và âm thanh. MP3 chỉ chứa âm thanh.|Video nào được tải xuống?|Chỉ chuyển nội dung mà YouTube và chủ sở hữu quyền liên quan cho phép tải.|Điều khoản YouTube|Ngôn ngữ|Đang chuyển đổi…|Đã chuyển đổi|Dán liên kết trực tiếp vào trường nhập.|Kiểm tra liên kết, định dạng và quyền tải.|Máy chủ không khả dụng. Vui lòng thử lại sau.|Máy chủ đang bận. Thử lại sau ít phút.|Đã hết thời gian. Hãy thử video ngắn hơn.|Không chuyển đổi được. Kiểm tra trạng thái, thời lượng và định dạng.'),
    'ar': ('العربية', 'ar', 'محول يوتيوب مجاني إلى MP4 وMP3|حوّل مقاطع يوتيوب المسموح بتنزيلها إلى MP4 أو MP3.|حوّل روابط يوتيوب|إلى فيديو أو صوت.|ألصق الرابط واختر صيغة الحفظ.|مساعدة|رابط يوتيوب|لصق|صيغة الملف|فيديو|صوت|لدي إذن بتنزيل هذا الفيديو وتحويله.|تحويل|إعلان|ملفك جاهز|تنزيل|ما الروابط المدعومة؟|تدعم الخدمة فيديوهات يوتيوب وShorts بحد أقصى 10 دقائق و120 ميغابايت.|ما الفرق بين MP4 وMP3؟|يحتوي MP4 على فيديو وصوت. يحتوي MP3 على الصوت فقط.|ما الفيديوهات التي يمكن تنزيلها؟|حوّل فقط المحتوى الذي يسمح يوتيوب وأصحاب الحقوق المعنيون بتنزيله.|شروط خدمة يوتيوب|اللغة|جارٍ التحويل…|اكتمل التحويل|ألصق الرابط مباشرة في الحقل.|تحقق من الرابط والصيغة وإذن التنزيل.|الخادم غير متاح. حاول لاحقًا.|الخادم مشغول. حاول بعد قليل.|انتهت مهلة التحويل. جرّب فيديو أقصر.|تعذّر التحويل. تحقق من توفر الفيديو ومدته وصيغته.'),
    'hi': ('हिन्दी', 'hi', 'मुफ़्त YouTube से MP4 या MP3 कन्वर्टर|अनुमति प्राप्त YouTube वीडियो और Shorts को MP4 या MP3 में बदलें।|YouTube लिंक को|वीडियो या ऑडियो में बदलें।|लिंक पेस्ट करें और फ़ॉर्मैट चुनें।|मदद|YouTube लिंक|पेस्ट करें|फ़ाइल फ़ॉर्मैट|वीडियो|ऑडियो|मुझे यह वीडियो डाउनलोड और बदलने की अनुमति है।|बदलें|विज्ञापन|आपकी फ़ाइल तैयार है|डाउनलोड करें|कौन से लिंक इस्तेमाल कर सकते हैं?|YouTube वीडियो और Shorts के लिंक इस्तेमाल करें। अधिकतम 10 मिनट और 120 MB।|MP4 और MP3 में क्या अंतर है?|MP4 में वीडियो और आवाज़ होती है। MP3 में सिर्फ़ आवाज़ होती है।|कौन से वीडियो डाउनलोड कर सकते हैं?|केवल वही सामग्री बदलें जिसके डाउनलोड की अनुमति YouTube और संबंधित अधिकारधारक देते हैं।|YouTube सेवा की शर्तें|भाषा|फ़ाइल बदली जा रही है…|फ़ाइल तैयार है|लिंक सीधे बॉक्स में पेस्ट करें।|लिंक, फ़ॉर्मैट और अनुमति जाँचें।|सर्वर उपलब्ध नहीं है। बाद में प्रयास करें।|सर्वर व्यस्त है। थोड़ी देर बाद प्रयास करें।|समय सीमा पार हुई। छोटा वीडियो आज़माएँ।|फ़ाइल नहीं बदली जा सकी। उपलब्धता, अवधि और फ़ॉर्मैट जाँचें।'),
    'id': ('Bahasa Indonesia', 'id', 'Konverter YouTube ke MP4 atau MP3 Gratis|Konversi video dan Shorts YouTube yang diizinkan ke MP4 atau MP3.|Ubah tautan YouTube|menjadi video atau audio.|Tempel tautan dan pilih format.|Bantuan|Tautan YouTube|Tempel|Format berkas|Video|Audio|Saya memiliki izin untuk mengunduh dan mengonversi video ini.|Konversi|Iklan|Berkas siap|Unduh|Tautan mana yang didukung?|Gunakan tautan video atau Shorts YouTube. Maksimal 10 menit dan 120 MB.|Apa perbedaan MP4 dan MP3?|MP4 berisi video dan suara. MP3 hanya berisi suara.|Video apa yang boleh diunduh?|Konversi hanya konten yang diizinkan oleh YouTube dan pemegang hak terkait.|Persyaratan YouTube|Bahasa|Sedang mengonversi…|Konversi selesai|Tempel tautan langsung di kolom.|Periksa tautan, format, dan izin unduh.|Server tidak tersedia. Coba lagi nanti.|Server sibuk. Coba lagi sebentar.|Waktu habis. Coba video yang lebih pendek.|Konversi gagal. Periksa ketersediaan, durasi, dan format.'),
    'de': ('Deutsch', 'de', 'Kostenloser YouTube-Konverter für MP4 und MP3|Erlaubte YouTube-Videos und Shorts in MP4 oder MP3 umwandeln.|YouTube-Links|in Video oder Audio umwandeln.|Füge einen Link ein und wähle ein Format.|Hilfe|YouTube-Link|Einfügen|Dateiformat|Video|Audio|Ich darf dieses Video herunterladen und umwandeln.|Umwandeln|Anzeige|Deine Datei ist fertig|Herunterladen|Welche Links funktionieren?|YouTube-Videos und Shorts werden unterstützt. Maximal 10 Minuten und 120 MB.|Was ist der Unterschied zwischen MP4 und MP3?|MP4 enthält Bild und Ton. MP3 enthält nur Ton.|Welche Videos darf ich herunterladen?|Wandle nur Inhalte um, deren Download YouTube und die jeweiligen Rechteinhaber erlauben.|YouTube-Nutzungsbedingungen|Sprache|Konvertierung läuft…|Konvertierung abgeschlossen|Füge den Link direkt in das Feld ein.|Prüfe den Link, das Format und die Downloadberechtigung.|Der Server ist nicht erreichbar. Versuche es später erneut.|Der Server ist ausgelastet. Versuche es gleich erneut.|Zeitlimit erreicht. Versuche es mit einem kürzeren Video.|Konvertierung fehlgeschlagen. Prüfe Verfügbarkeit, Länge und Format.'),
    'fr': ('Français', 'fr', 'Convertisseur YouTube gratuit en MP4 ou MP3|Convertissez les vidéos YouTube autorisées en MP4 ou MP3.|Convertissez vos liens YouTube|en vidéo ou en audio.|Collez un lien et choisissez un format.|Aide|Lien YouTube|Coller|Format|Vidéo|Audio|Je suis autorisé à télécharger et convertir cette vidéo.|Convertir|Publicité|Votre fichier est prêt|Télécharger|Quels liens puis-je utiliser ?|Les vidéos et Shorts YouTube sont pris en charge. Maximum 10 minutes et 120 Mo.|Quelle différence entre MP4 et MP3 ?|MP4 contient la vidéo et le son. MP3 contient uniquement le son.|Quelles vidéos puis-je télécharger ?|Convertissez uniquement le contenu autorisé par YouTube et les titulaires de droits concernés.|Conditions YouTube|Langue|Conversion en cours…|Conversion terminée|Collez le lien dans le champ.|Vérifiez le lien, le format et les autorisations.|Serveur indisponible. Réessayez plus tard.|Le service est occupé. Réessayez bientôt.|Délai dépassé. Essayez une vidéo plus courte.|Échec de la conversion. Vérifiez la disponibilité, la durée et le format.'),
    "ko": ("한국어", "ko", """유튜브 MP4·MP3 무료 변환
다운로드가 허용된 유튜브 영상을 MP4 또는 MP3 파일로 저장하세요.
유튜브 링크를|영상과 음원으로.|링크를 붙여넣고 저장할 형식을 선택하세요.|이용 안내|유튜브 링크|붙여넣기|저장 형식|동영상|오디오
이 영상의 다운로드와 변환이 허용되어 있습니다.|변환 시작|광고|파일이 준비됐어요|다운로드
어떤 링크를 넣을 수 있나요?|유튜브 일반 영상과 Shorts 링크를 사용할 수 있습니다. 최대 10분, 결과 파일은 최대 120MB입니다.
MP4와 MP3의 차이는 뭔가요?|MP4는 영상과 소리를 저장합니다. MP3는 소리만 저장합니다.
어떤 영상을 다운로드할 수 있나요?|유튜브와 해당 권리자가 허용한 영상만 변환하세요.|유튜브 이용약관|언어
변환 중입니다. 영상 길이에 따라 시간이 걸릴 수 있어요.|변환 완료|링크 입력란에 직접 붙여넣어 주세요.
유튜브 링크, 저장 형식, 다운로드 권한을 확인해주세요.|변환 서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요.|변환 작업이 많습니다. 잠시 뒤 다시 시도해주세요.|변환 시간이 초과됐습니다. 더 짧은 영상으로 시도해주세요.|변환에 실패했습니다. 영상 공개 여부, 길이, 저장 형식을 확인해주세요."""),
    "en": ("English", "en", """Free YouTube to MP4 or MP3 Converter
Convert eligible YouTube videos and Shorts to downloadable MP4 video or MP3 audio files.
Turn YouTube links|into video or audio.|Paste a link and choose a format to save.|Help|YouTube link|Paste|File format|Video|Audio
I have permission to download and convert this video.|Convert|Advertisement|Your file is ready|Download
Which links can I use?|Use a YouTube video or Shorts link. Videos can be up to 10 minutes long and output files up to 120 MB.
What is the difference between MP4 and MP3?|MP4 includes video and sound. MP3 contains audio only.
Which videos may I download?|Only convert content that YouTube and any applicable rights holders authorize you to download.|YouTube Terms of Service|Language
Converting. This may take a moment depending on the video length.|Conversion complete|Paste the link directly into the input field.
Check your YouTube link, format and permission to download.|The conversion server is unavailable. Please try again later.|The converter is busy. Try again shortly.|The conversion timed out. Try a shorter video.|Conversion failed. Check the video's availability, length and format."""),
    "ja": ("日本語", "ja", """YouTubeをMP4・MP3に無料変換
ダウンロードが許可されたYouTube動画やショートをMP4またはMP3で保存できます。
YouTubeのリンクを|動画や音声に。|リンクを貼り付け、保存形式を選んでください。|使い方|YouTubeリンク|貼り付け|保存形式|動画|音声
この動画のダウンロードと変換は許可されています。|変換する|広告|ファイルの準備ができました|ダウンロード
どのリンクが使えますか？|YouTube動画とショートのリンクに対応しています。最長10分、出力ファイルは最大120MBです。
MP4とMP3の違いは？|MP4は映像と音声、MP3は音声だけを保存します。
どの動画をダウンロードできますか？|YouTubeおよび該当する権利者がダウンロードを認めている動画のみ変換してください。|YouTube利用規約|言語
変換しています。動画の長さによって時間がかかる場合があります。|変換完了|入力欄に直接リンクを貼り付けてください。
YouTubeリンク、保存形式、ダウンロードの許可を確認してください。|変換サーバーに接続できません。後で再試行してください。|変換処理が混み合っています。しばらくしてから再試行してください。|変換がタイムアウトしました。短い動画でお試しください。|変換できませんでした。動画の公開状態、長さ、形式を確認してください。"""),
    "zh-cn": ("简体中文", "zh-Hans", """YouTube 免费转 MP4 或 MP3
将允许下载的 YouTube 视频和 Shorts 转换为 MP4 视频或 MP3 音频。
将 YouTube 链接|转换为视频或音频。|粘贴链接，然后选择要保存的格式。|使用帮助|YouTube 链接|粘贴|文件格式|视频|音频
我有权下载并转换此视频。|开始转换|广告|文件已准备好|下载
支持哪些链接？|支持 YouTube 视频和 Shorts 链接。视频最长 10 分钟，输出文件最大 120 MB。
MP4 和 MP3 有什么区别？|MP4 包含画面和声音，MP3 仅包含音频。
哪些视频可以下载？|请仅转换已获 YouTube 及相关权利人许可下载的视频。|YouTube 服务条款|语言
正在转换，所需时间取决于视频长度。|转换完成|请直接将链接粘贴到输入框中。
请检查 YouTube 链接、文件格式和下载权限。|转换服务器暂不可用，请稍后重试。|转换任务繁忙，请稍后重试。|转换超时，请尝试较短的视频。|转换失败，请检查视频的可用性、时长和格式。"""),
    "es": ("Español", "es", """Convertidor gratuito de YouTube a MP4 o MP3
Convierte vídeos y Shorts de YouTube cuya descarga esté autorizada a MP4 o MP3.
Convierte enlaces de YouTube|en vídeo o audio.|Pega un enlace y elige el formato de descarga.|Ayuda|Enlace de YouTube|Pegar|Formato de archivo|Vídeo|Audio
Tengo permiso para descargar y convertir este vídeo.|Convertir|Publicidad|Tu archivo está listo|Descargar
¿Qué enlaces puedo usar?|Puedes usar enlaces de vídeos y Shorts de YouTube. Límite de 10 minutos por vídeo y 120 MB por archivo.
¿Qué diferencia hay entre MP4 y MP3?|MP4 guarda vídeo y sonido. MP3 guarda solo audio.
¿Qué vídeos puedo descargar?|Convierte solo contenido cuya descarga esté autorizada por YouTube y los titulares pertinentes.|Condiciones de YouTube|Idioma
Convirtiendo. El tiempo depende de la duración del vídeo.|Conversión completada|Pega el enlace directamente en el campo.
Comprueba el enlace, el formato y el permiso de descarga.|El servidor de conversión no está disponible. Vuelve a intentarlo más tarde.|El convertidor está ocupado. Inténtalo de nuevo en unos instantes.|Se agotó el tiempo de conversión. Prueba un vídeo más corto.|No se pudo convertir. Comprueba la disponibilidad, la duración y el formato del vídeo."""),
    "pt-br": ("Português (Brasil)", "pt-BR", """Conversor grátis de YouTube para MP4 ou MP3
Converta vídeos e Shorts do YouTube com download autorizado em arquivos MP4 ou MP3.
Transforme links do YouTube|em vídeo ou áudio.|Cole o link e escolha o formato para baixar.|Ajuda|Link do YouTube|Colar|Formato de arquivo|Vídeo|Áudio
Tenho permissão para baixar e converter este vídeo.|Converter|Publicidade|Seu arquivo está pronto|Baixar
Quais links posso usar?|Use links de vídeos e Shorts do YouTube. O vídeo pode ter até 10 minutos e o arquivo até 120 MB.
Qual é a diferença entre MP4 e MP3?|MP4 contém vídeo e som. MP3 contém apenas áudio.
Quais vídeos posso baixar?|Converta apenas conteúdo cujo download seja autorizado pelo YouTube e pelos titulares de direitos aplicáveis.|Termos de Serviço do YouTube|Idioma
Convertendo. O tempo depende da duração do vídeo.|Conversão concluída|Cole o link diretamente no campo.
Confira o link, o formato e a permissão para baixar.|O servidor de conversão está indisponível. Tente novamente mais tarde.|O conversor está ocupado. Tente novamente em instantes.|A conversão excedeu o tempo limite. Tente um vídeo mais curto.|Não foi possível converter. Confira a disponibilidade, a duração e o formato do vídeo."""),
}
LANGUAGES = {
    key: (label, tag, dict(zip(KEYS, text.replace("\n", "|").split("|"))))
    for key, (label, tag, text) in LANGUAGES.items()
}
# The titles include a pipe used as a visual separator.


FREE_LABEL = {
    'vi': 'Chuyển đổi miễn phí',
    'ar': 'تحويل مجاني',
    'hi': 'मुफ़्त कन्वर्टर',
    'id': 'Konversi gratis',
    'de': 'Kostenlos umwandeln',
    'fr': 'Conversion gratuite',
    "ko": "무료 변환",
    "en": "Free converter",
    "ja": "無料変換",
    "zh-cn": "免费转换",
    "es": "Conversión gratuita",
    "pt-br": "Conversão grátis",
}

QUALITY_COPY = {
    'vi': ('Độ phân giải tối đa', 'Tốc độ bit âm thanh', 'Nếu độ phân giải đã chọn không có, tệp sẽ được lưu với độ phân giải thấp hơn.'),
    'ar': ('الدقة القصوى', 'معدل بت الصوت', 'إذا لم تتوفر الدقة المحددة، تُستخدم دقة أقل.'),
    'hi': ('अधिकतम रिज़ॉल्यूशन', 'ऑडियो बिटरेट', 'चुना गया रिज़ॉल्यूशन उपलब्ध न होने पर कम रिज़ॉल्यूशन इस्तेमाल होगा।'),
    'id': ('Resolusi maksimum', 'Laju bit audio', 'Jika pilihan tidak tersedia, resolusi yang lebih rendah digunakan.'),
    'de': ('Maximale Auflösung', 'Audio-Bitrate', 'Falls die gewählte Auflösung nicht verfügbar ist, wird eine niedrigere verwendet.'),
    'fr': ('Résolution maximale', 'Débit audio', 'Une résolution inférieure est utilisée si la résolution choisie est indisponible.'),
    "ko": ("최대 해상도", "오디오 비트레이트", "원본에 선택한 해상도가 없으면 더 낮은 화질로 저장됩니다."),
    "en": ("Maximum resolution", "Audio bitrate", "If the selected resolution is unavailable, a lower resolution is used."),
    "ja": ("最大解像度", "音声ビットレート", "選んだ解像度が利用できない場合は、低い解像度で保存します。"),
    "zh-cn": ("最高分辨率", "音频比特率", "所选分辨率不可用时，将使用较低的分辨率。"),
    "es": ("Resolución máxima", "Tasa de bits de audio", "Si la resolución elegida no está disponible, se utiliza una inferior."),
    "pt-br": ("Resolução máxima", "Taxa de bits do áudio", "Se a resolução selecionada não estiver disponível, será usada uma menor."),
}


def preferred_language(header):
    choices = []
    for item in header.split(","):
        lang, _, quality = item.strip().lower().partition(";")
        try:
            weight = float(quality[2:]) if quality.startswith("q=") else 1
        except ValueError:
            continue
        if 0 < weight <= 1:
            choices.append((weight, lang))
    for _, lang in sorted(choices, key=lambda pair: pair[0], reverse=True):
        if lang == "zh" or lang.startswith("zh-"):
            return "zh-cn"
        if lang == "pt" or lang.startswith("pt-"):
            return "pt-br"
        base = lang.split("-")[0]
        if base in LANGUAGES:
            return base
    return "en"


def public_origin():
    value = (os.getenv("PUBLIC_ORIGIN") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    try:
        url = urlsplit(value)
    except ValueError:
        return ""
    if url.scheme in {"http", "https"} and url.hostname and not any((url.path, url.query, url.fragment, url.username, url.password)):
        return value
    return ""


def alternates(origin):
    for key, (_, tag, _) in LANGUAGES.items():
        yield tag, f"{origin}/{key}/"
    yield "x-default", f"{origin}/en/"


def localized_page(template, locale, ad):
    _, tag, messages = LANGUAGES[locale]
    origin = public_origin()
    if origin:
        seo = f'<link rel="canonical" href="{escape(origin)}/{locale}/">' + "".join(
            f'<link rel="alternate" hreflang="{tag}" href="{escape(url)}">'
            for tag, url in alternates(origin)
        )
    else:
        seo = '<meta name="robots" content="noindex">'
    links = "".join(
        f'<a href="/{key}/" hreflang="{lang}" lang="{lang}"' +
        (' aria-current="page"' if key == locale else '') + f'>{escape(label)}</a>'
        for key, (label, lang, _) in LANGUAGES.items()
    )
    values = {k: escape(v) for k, v in messages.items()}
    values["free_label"] = escape(FREE_LABEL[locale])
    values.update(zip(("video_quality", "audio_quality", "video_hint"), map(escape, QUALITY_COPY[locale])))
    client_keys = ("busy", "done", "paste_error", "invalid", "unavailable", "capacity", "timeout", "failed")
    values.update(lang=tag, locale=locale, seo=seo, languages=links,
                  ad_slot=ad.replace("{{ad}}", values["ad"]),
                  ui=escape(json.dumps({k: messages[k] for k in client_keys})))
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def sitemap(origin):
    links = "".join(
        f'<xhtml:link rel="alternate" hreflang="{tag}" href="{escape(url)}"/>'
        for tag, url in alternates(origin)
    )
    urls = "".join(f'<url><loc>{escape(origin)}/{key}/</loc>{links}</url>' for key in LANGUAGES)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">' + urls + '</urlset>')
