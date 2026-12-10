# -*- coding: utf-8 -*-
"""User-facing text in English and Turkish. Add a language by adding a dict."""
import os
import sys
import locale

STRINGS = {
    "en": {
        # analyze
        "title_analyze": "iCLOUD PHOTO CLEANER - ANALYZE  (read-only, deletes nothing)",
        "menu": "  1 = Trial run (first 200 photos, a few minutes)\n  2 = Analyze everything (leave it running)",
        "menu_ask": "Your choice (1/2): ",
        "no_source": "Could not find your iCloud Photos folder automatically.",
        "paste_source": "Open it in File Explorer, copy the path from the address bar and paste it here:",
        "folder_not_found": "Folder not found. Exiting.",
        "source": "Source : {0}",
        "output": "Output : {0}",
        "output_inside": "ERROR: the output folder cannot be inside the iCloud folder (it would be uploaded). Change output_folder in config.json.",
        "scanning": "Scanning files...",
        "found": "Found {0} photos and {1} videos.",
        "no_gpu": "WARNING: no CUDA GPU found, running on CPU - this will be much slower.",
        "gpu": "GPU: {0}",
        "loading_clip": "Loading CLIP model (downloads ~1.7 GB the first time)...",
        "loading_faces": "Loading face recognition model...",
        "progress_photos": "Photos: {0} already done, {1} to go.",
        "analyzed": "  photos {0}/{1}  ({2:.1f}/s, ~{3:.0f} min left)",
        "cannot_open": "  cannot open: {0} ({1})",
        "videos_start": "Videos: {0} already done, {1} to go ({2} Live Photo parts skipped).",
        "videos_progress": "  videos {0}/{1}",
        "no_ffmpeg": "Videos skipped: ffmpeg not found (pip install imageio-ffmpeg).",
        "videos_off": "Videos skipped (analyze_videos is false in config.json).",
        "dups_found": "{0} photos are near-duplicates of another photo.",
        "done_analyze": "ANALYSIS DONE. Next: open the review page (menu option 2, or 2_REVIEW.bat).",
        "stopped": "Stopped. Run it again to continue where it left off.",
        "crash": "Something went wrong. Please open an issue on GitHub with the message above.",
        # review
        "no_analysis": "No analysis found. Analyze your photos first (menu option 1, or 1_ANALYZE.bat).",
        "only_test": "NOTE: only the TEST analysis was found. Analyze again and choose 2 to include everything.",
        "loaded": "Loaded the analysis of {0} photos and {1} videos.",
        "thumbs": "Preparing thumbnails for {0} items (cached after the first run)...",
        "faces_grouped": "Grouped {0} faces into {1} people.",
        "page": "Page: {0}",
        # delete
        "no_list": "No delete_list.txt found in your Downloads folder.\nOpen the review page (menu option 2) and click 'Save delete list' first.",
        "list": "List: {0}",
        "list_count": "{0} items in the list, {1} can be deleted",
        "list_skipped": " ({0} already gone or unknown, skipped)",
        "first_run": "FIRST RUN: only 5 items will be deleted as a sync test.\nAfterwards, check on your iPhone that they appear in Photos > Albums > Recently Deleted.",
        "and_more": "    ... and {0} more",
        "confirm": "Type DELETE (in capitals) and press Enter to delete {0} items from iCloud: ",
        "confirm_word": "DELETE",
        "cancelled": "Cancelled. Nothing was deleted.",
        "deleted": "Deleted: {0}   Failed: {1}",
        "failed": "  failed: {0}",
        "log": "Log of deleted files: {0}",
        "check_now": "NOW CHECK: wait 1-2 minutes, then on your iPhone open\n   Photos > Albums > Recently Deleted\n  - If they are there: run Delete again (menu option 3) to delete the rest.\n  - If not: STOP. Your iCloud for Windows version may not sync deletions;\n    delete them from your iPhone or iCloud.com instead.",
        "recoverable": "They stay in 'Recently Deleted' on your iPhone for 30 days if you change your mind.",
        # launcher (.exe)
        "l_title": "iCloud Photo Cleaner {0}",
        "l_menu": "  1 = Analyze photos\n  2 = Open the review page\n  3 = Delete the photos you marked\n  4 = Settings (config.json)\n  5 = Exit",
        "l_ask": "Choose (1-5): ",
        "l_back": "Press Enter to return to the menu...",
        "l_exit": "Press Enter to close...",
        "l_first": "FIRST START: downloading the tools this program needs (about 4 GB, once).\nThis takes 10-30 minutes depending on your internet. Please keep this window open.",
        "l_step": "[{0}/{1}] {2}",
        "l_dl_python": "Downloading Python runtime",
        "l_dl_pip": "Setting up the package installer",
        "l_dl_torch": "Downloading PyTorch with GPU support (the big one, ~3 GB)",
        "l_dl_rest": "Downloading the remaining packages",
        "l_ready": "Setup complete.",
        "l_update": "Updating the installed packages...",
        "l_fail": "Setup failed: {0}\nCheck your internet connection and start the program again; it continues where it stopped.\nIf it keeps failing, please open an issue on GitHub with this message.",
        "l_hash": "The downloaded Python runtime does not match the expected checksum. Not using it.",
        "l_config": "Opening settings: {0}\nSave the file and close Notepad, then come back here.",
        "l_where": "Program files: {0}",
    },
    "tr": {
        "title_analyze": "iCLOUD FOTO AYIKLAYICI - ANALİZ  (sadece okur, hiçbir şey silmez)",
        "menu": "  1 = Deneme (ilk 200 fotoğraf, birkaç dakika)\n  2 = Hepsini analiz et (çalışır bırak)",
        "menu_ask": "Seçimin (1/2): ",
        "no_source": "iCloud Fotoğraflar klasörü otomatik bulunamadı.",
        "paste_source": "Dosya Gezgini'nde aç, adres çubuğundaki yolu kopyala ve buraya yapıştır:",
        "folder_not_found": "Klasör bulunamadı. Çıkılıyor.",
        "source": "Kaynak : {0}",
        "output": "Çıktı  : {0}",
        "output_inside": "HATA: Çıktı klasörü iCloud klasörünün içinde olamaz (iCloud'a yüklenir). config.json'da output_folder'ı değiştir.",
        "scanning": "Dosyalar taranıyor...",
        "found": "{0} fotoğraf ve {1} video bulundu.",
        "no_gpu": "UYARI: Ekran kartı (CUDA) bulunamadı, işlemci ile çalışacak - çok daha yavaş olur.",
        "gpu": "Ekran kartı: {0}",
        "loading_clip": "CLIP modeli yükleniyor (ilk seferde ~1.7 GB indirir)...",
        "loading_faces": "Yüz tanıma modeli yükleniyor...",
        "progress_photos": "Fotoğraflar: {0} tanesi daha önce yapılmış, {1} kaldı.",
        "analyzed": "  fotoğraf {0}/{1}  ({2:.1f}/sn, kalan ~{3:.0f} dk)",
        "cannot_open": "  açılamadı: {0} ({1})",
        "videos_start": "Videolar: {0} tanesi daha önce yapılmış, {1} kaldı ({2} Live Photo parçası atlandı).",
        "videos_progress": "  video {0}/{1}",
        "no_ffmpeg": "Videolar atlandı: ffmpeg bulunamadı (pip install imageio-ffmpeg).",
        "videos_off": "Videolar atlandı (config.json'da analyze_videos false).",
        "dups_found": "{0} fotoğraf başka bir fotoğrafın benzeri/kopyası.",
        "done_analyze": "ANALİZ BİTTİ. Sıradaki adım: ayıklama sayfasını aç (menüde 2, ya da 2_REVIEW.bat).",
        "stopped": "Durduruldu. Tekrar çalıştırırsan kaldığı yerden devam eder.",
        "crash": "Bir hata oldu. Yukarıdaki mesajı GitHub'da Issues bölümüne yaz.",
        "no_analysis": "Analiz bulunamadı. Önce fotoğrafları analiz et (menüde 1, ya da 1_ANALYZE.bat).",
        "only_test": "DİKKAT: Sadece DENEME analizi bulundu. Hepsi için analizi tekrar çalıştırıp 2'yi seç.",
        "loaded": "{0} fotoğraf ve {1} videonun analizi okundu.",
        "thumbs": "{0} öğe için küçük resim hazırlanıyor (sonraki açılışlarda hazır olur)...",
        "faces_grouped": "{0} yüz {1} kişiye gruplandı.",
        "page": "Sayfa: {0}",
        "no_list": "İndirilenler klasöründe delete_list.txt bulunamadı.\nÖnce ayıklama sayfasını (menüde 2) açıp 'Silme listesini kaydet'e bas.",
        "list": "Liste: {0}",
        "list_count": "Listede {0} öğe var, silinebilir durumda olan: {1}",
        "list_skipped": " ({0} tanesi zaten yok ya da tanınmadı, atlanacak)",
        "first_run": "İLK SEFER: Deneme olarak sadece 5 öğe silinecek.\nSonra iPhone'da Fotoğraflar > Albümler > Son Silinenler'de göründüklerini kontrol et.",
        "and_more": "    ... ve {0} tane daha",
        "confirm": "{0} öğeyi iCloud'dan silmek için büyük harfle SIL yaz ve Enter'a bas: ",
        "confirm_word": "SIL",
        "cancelled": "Vazgeçildi, hiçbir şey silinmedi.",
        "deleted": "Silinen: {0}   Silinemeyen: {1}",
        "failed": "  silinemedi: {0}",
        "log": "Silinenlerin listesi: {0}",
        "check_now": "ŞİMDİ KONTROL ET: 1-2 dakika bekle, sonra iPhone'da\n   Fotoğraflar > Albümler > Son Silinenler\n  - Oradaysalar: Silme adımını tekrar çalıştır (menüde 3), kalanları siler.\n  - Değillerse: DUR. iCloud sürümün bilgisayardan silmeyi desteklemiyor olabilir;\n    iPhone'dan veya iCloud.com'dan sil.",
        "recoverable": "iPhone'da 30 gün boyunca 'Son Silinenler'de durur; fikrini değiştirirsen oradan geri alabilirsin.",
        "l_title": "iCloud Foto Ayıklayıcı {0}",
        "l_menu": "  1 = Fotoğrafları analiz et\n  2 = Ayıklama sayfasını aç\n  3 = İşaretlediğin fotoğrafları sil\n  4 = Ayarlar (config.json)\n  5 = Çıkış",
        "l_ask": "Seçimin (1-5): ",
        "l_back": "Menüye dönmek için Enter'a bas...",
        "l_exit": "Kapatmak için Enter'a bas...",
        "l_first": "İLK AÇILIŞ: Programın ihtiyaç duyduğu araçlar indiriliyor (yaklaşık 4 GB, bir kere).\nİnternet hızına göre 10-30 dakika sürer. Lütfen bu pencereyi kapatma.",
        "l_step": "[{0}/{1}] {2}",
        "l_dl_python": "Python indiriliyor",
        "l_dl_pip": "Paket yükleyici kuruluyor",
        "l_dl_torch": "Ekran kartı destekli PyTorch indiriliyor (en büyüğü, ~3 GB)",
        "l_dl_rest": "Kalan paketler indiriliyor",
        "l_ready": "Kurulum tamamlandı.",
        "l_update": "Kurulu paketler güncelleniyor...",
        "l_fail": "Kurulum başarısız: {0}\nİnternet bağlantını kontrol edip programı tekrar aç; kaldığı yerden devam eder.\nSorun sürerse bu mesajla GitHub'da Issues bölümüne yaz.",
        "l_hash": "İndirilen Python dosyası beklenen sağlama değeriyle eşleşmiyor. Kullanılmayacak.",
        "l_config": "Ayarlar açılıyor: {0}\nDosyayı kaydedip Not Defteri'ni kapat, sonra buraya dön.",
        "l_where": "Program dosyaları: {0}",
    },
}

# Text of the review page (sent to the browser)
PAGE = {
    "en": {
        "title": "Photo Review", "cleanup": "Clean up", "rest": "Everything else",
        "save": "Save delete list", "saved": "saved to your Downloads folder",
        "to_delete": "To delete: <b>{n}</b> items · {mb} MB", "nothing": "No items selected.",
        "select_all": "Select all", "select_none": "Select none", "empty": "Nothing here.",
        "keep": "KEEP", "delete": "DELETE",
        "dups": "Duplicates", "blurry": "Blurry / Dark", "shots": "Screenshots", "docs": "Documents / Receipts",
        "vdups": "Duplicate videos", "vshort": "Short clips", "me": "Me",
        "help_dups": "Several shots of the same moment. The best one in each group is marked green KEEP; the others are pre-selected for deletion. Click a photo to change it.",
        "help_blurry": "Very low sharpness or very dark. All pre-selected; click the ones you want to keep.",
        "help_shots": "Phone screenshots. Nothing pre-selected: use 'Select all' and then unselect the ones you still need.",
        "help_docs": "Photos of documents, receipts and notes. Nothing pre-selected.",
        "help_vdups": "The same video saved more than once. The best copy is marked KEEP; the others are pre-selected.",
        "help_vshort": "Videos shorter than {s} seconds, often recorded by accident. Nothing pre-selected. Live Photos are never listed here.",
        "help_topic": "Photos the tool put under this topic. Nothing pre-selected; click any you don't need.",
        "help_me": "Which of these people is you? Click every group that is you (the same person can appear in a few groups). Your photos then appear below.",
        "me_none": "No faces were found in the analysis.",
        "me_pick_first": "Pick yourself above to see your photos.",
        "photos": "photos", "is_me": "This is me",
    },
    "tr": {
        "title": "Fotoğraf Ayıklama", "cleanup": "Temizlik", "rest": "Kalan fotoğraflar",
        "save": "Silme listesini kaydet", "saved": "liste İndirilenler klasörüne kaydedildi",
        "to_delete": "Silinecek: <b>{n}</b> öğe · {mb} MB", "nothing": "Hiçbir şey seçilmedi.",
        "select_all": "Hepsini seç", "select_none": "Hiçbirini seçme", "empty": "Burada bir şey yok.",
        "keep": "KALSIN", "delete": "SİLİNECEK",
        "dups": "Kopyalar", "blurry": "Bulanık / Karanlık", "shots": "Ekran görüntüleri", "docs": "Belgeler / Fişler",
        "vdups": "Kopya videolar", "vshort": "Kısa klipler", "me": "Ben",
        "help_dups": "Aynı anın birden çok çekimi. Her grupta en iyisi yeşil KALSIN ile işaretli, diğerleri silinmek üzere seçili. Değiştirmek için fotoğrafa tıkla.",
        "help_blurry": "Netliği çok düşük ya da çok karanlık çıkanlar. Hepsi seçili geliyor; kalmasını istediklerine tıkla.",
        "help_shots": "Telefon ekran görüntüleri. Hiçbiri seçili gelmiyor: 'Hepsini seç' de, sonra lazım olanları geri al.",
        "help_docs": "Belge, fiş ve not fotoğrafları. Hiçbiri seçili gelmiyor.",
        "help_vdups": "Birden fazla kaydedilmiş aynı video. En iyi kopya KALSIN ile işaretli, diğerleri seçili geliyor.",
        "help_vshort": "{s} saniyeden kısa, çoğu yanlışlıkla çekilmiş videolar. Hiçbiri seçili gelmiyor. Live Photo'lar burada asla listelenmez.",
        "help_topic": "Programın bu konuya koyduğu fotoğraflar. Hiçbiri seçili gelmiyor; gereksiz gördüklerine tıkla.",
        "help_me": "Bu kişilerden hangisi sensin? Sen olan her gruba tıkla (aynı kişi birkaç grupta çıkabilir). Fotoğrafların aşağıda görünür.",
        "me_none": "Analizde yüz bulunamadı.",
        "me_pick_first": "Fotoğraflarını görmek için yukarıdan kendini seç.",
        "photos": "fotoğraf", "is_me": "Bu benim",
    },
}


def detect_language(setting="auto"):
    setting = (os.environ.get("PC_LANG") or setting or "auto").lower()
    if setting in STRINGS:
        return setting
    try:
        if sys.platform == "win32":
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F:  # LANG_TURKISH
                return "tr"
            return "en"
        loc = (locale.getlocale()[0] or os.environ.get("LANG") or "").lower()
        return "tr" if loc.startswith("tr") else "en"
    except Exception:
        return "en"


LANG = "en"


def set_language(setting):
    global LANG
    LANG = detect_language(setting)
    return LANG


def t(key, *args):
    s = STRINGS.get(LANG, STRINGS["en"]).get(key) or STRINGS["en"][key]
    return s.format(*args) if args else s


def page_strings():
    return PAGE.get(LANG, PAGE["en"])
