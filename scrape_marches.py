# -*- coding: utf-8 -*-
import argparse
import time
import unicodedata
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager


SEARCH_URL = (
    "https://www.marchespublics.gov.ma/"
    "index.php?page=entreprise.EntrepriseAdvancedSearch"
    "&searchAnnCons="
)


def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def select_domain(driver, domaine: str):
    if not domaine:
        return
    wait = WebDriverWait(driver, 15)
    print(f"🔍 Sélection du domaine d'activité: '{domaine}'")

    # Attendre que l’overlay disparaisse s’il est visible
    try:
        wait.until(EC.invisibility_of_element_located((By.ID, "contentFicheConseil")))
    except:
        # Si toujours visible, forcer la disparition
        try:
            driver.execute_script("document.getElementById('contentFicheConseil').style.display='none';")
        except:
            pass

    # Trouver le bouton et scroller vers lui
    link_elem = wait.until(
        EC.element_to_be_clickable((By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_domaineActivite_linkDisplay"))
    )
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", link_elem)
    time.sleep(0.5)
    link_elem.click()

    # Passer à la popup
    main_handle = driver.current_window_handle
    WebDriverWait(driver, 10).until(lambda d: len(d.window_handles) > 1)
    popup_handle = [h for h in driver.window_handles if h != main_handle][0]
    driver.switch_to.window(popup_handle)

    # Déplier les arborescences
    driver.execute_script(
        """
        document.querySelectorAll('ul.indent-ss-cat, ul.indent-cat').forEach(u=>u.style.display='block');
        document.querySelectorAll('img[id^="sous-cats_img_plus_moins_"]').forEach(i=>{
            if (i.src.indexOf('picto-plus.gif') !== -1) {
                i.src = i.src.replace('picto-plus.gif','picto-moins.gif');
            }
        });
        """
    )
    time.sleep(0.3)

    # Normaliser la recherche
    norm_input = normalize_text(domaine)
    tokens = [t for t in norm_input.replace(",", " ").split() if t]

    labels = driver.find_elements(By.TAG_NAME, "label")
    target_label = None
    for lbl in labels:
        try:
            text = lbl.text or ""
            norm_lbl = normalize_text(text)
            if all(tok in norm_lbl for tok in tokens):
                target_label = lbl
                break
        except Exception:
            continue

    if not target_label:
        try:
            target_label = driver.find_element(
                By.XPATH,
                f"//label[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{norm_input}')]"
            )
        except Exception:
            target_label = None

    if not target_label:
        print(f"⚠️ Domaine '{domaine}' introuvable dans la popup. Ignoré.")
        driver.switch_to.window(main_handle)
        return

    try:
        checkbox = target_label.find_element(By.XPATH, "./preceding::input[@type='checkbox'][1]")
        if not checkbox.is_selected():
            checkbox.click()
    except Exception as e:
        print(f"⚠️ impossible de cocher la checkbox du domaine: {e}")

    try:
        WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.ID, "ctl0_CONTENU_PAGE_validateButton"))
        ).click()
    except Exception as e:
        print(f"⚠️ Échec clic sur Valider dans la popup domaine: {e}")

    WebDriverWait(driver, 5).until(lambda d: len(d.window_handles) == 1)
    driver.switch_to.window(main_handle)
    time.sleep(0.5)


def fill_acheteur_public(driver, acheteur: str):
    if not acheteur:
        return
    wait = WebDriverWait(driver, 10)
    print(f"🔍 Remplissage acheteur public: '{acheteur}'")
    inp = wait.until(EC.visibility_of_element_located(
        (By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_orgName")))
    inp.clear()
    inp.send_keys(acheteur)
    time.sleep(0.5)
    inp.send_keys(Keys.TAB)
    time.sleep(0.2)


def fill_reference(driver, reference: str):
    if not reference:
        return
    wait = WebDriverWait(driver, 10)
    print(f"🔍 Remplissage référence: '{reference}'")
    try:
        ref_input = wait.until(EC.visibility_of_element_located(
            (By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_reference")
        ))
    except Exception as e:
        print(f"⚠️ champ Référence introuvable: {e}")
        return
    try:
        ref_input.clear()
        ref_input.send_keys(reference)
        driver.execute_script("arguments[0].dispatchEvent(new Event('input')); arguments[0].blur();", ref_input)
        time.sleep(0.2)
    except Exception as e:
        print(f"⚠️ Impossible de remplir la référence: {e}")


def launch_search(driver):
    print("🔎 Lancement de la recherche")
    WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_lancerRecherche"))
    ).click()


def fetch_marches_direct(driver, timeout=30):
    wait = WebDriverWait(driver, timeout)

    try:
        wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR,
            "table.table-results tbody tr:not(.dataTables_empty) span.ref"
        )))
    except TimeoutException:
        print("⚠️ Aucun marché trouvé ou délai dépassé lors de l’attente des résultats.")
        return []

    marches = []
    rows = driver.find_elements(
        By.CSS_SELECTOR,
        "table.table-results tbody tr:not(.dataTables_empty)"
    )
    for tr in rows:
        try:
            reference = tr.find_element(By.CSS_SELECTOR, "span.ref").text.strip()
            objet = tr.find_element(
                By.CSS_SELECTOR,
                "div[id$='_panelBlocObjet']"
            ).text.replace("Objet : ", "").strip().replace("\n", " ")
            acheteur = tr.find_element(
                By.CSS_SELECTOR,
                "div[id$='_panelBlocDenomination']"
            ).text.replace("Acheteur public : ", "").strip().replace("\n", " ")

            raw_lieu = tr.find_element(
                By.CSS_SELECTOR,
                "div[id$='_panelBlocLieuxExec']"
            ).text.strip()
            lieu_execution = raw_lieu.splitlines()[0].strip()

            raw_dt = tr.find_element(
                By.CSS_SELECTOR,
                "td[headers='cons_dateEnd'] .cloture-line"
            ).text.strip()
            date_str, time_str = raw_dt.split()
            date_limite_remise = datetime.strptime(
                f"{date_str} {time_str}", "%d/%m/%Y %H:%M"
            )

            marches.append({
                "reference": reference,
                "objet": objet,
                "acheteur_public": acheteur,
                "lieu_execution": lieu_execution,
                "date_limite_remise": date_limite_remise,
            })
        except Exception as e:
            print(f"⚠️ Échec parsing d’une ligne de résultat : {e}")
            continue

    return marches


def init_driver(headless=False):
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    service = Service(ChromeDriverManager(driver_version="138.0.7204.184").install())
    return webdriver.Chrome(service=service, options=opts)


def main():
    parser = argparse.ArgumentParser(
        description="Recherche de marchés publics avec filtres domaine, acheteur, référence"
    )
    parser.add_argument("--domaine", default="", help="Domaine d'activité")
    parser.add_argument("--acheteur", default="", help="Acheteur public")
    parser.add_argument("--reference", default="", help="Référence du marché")
    parser.add_argument("--url", default=SEARCH_URL, help="URL de la recherche avancée")
    parser.add_argument("--headless", action="store_true", help="Mode headless")
    args = parser.parse_args()

    print(f"🔍 Recherche avec : domaine='{args.domaine}', acheteur='{args.acheteur}', référence='{args.reference}'")
    driver = init_driver(headless=args.headless)
    try:
        driver.get(args.url)
        if args.domaine:
            select_domain(driver, args.domaine)
        if args.reference:
            fill_reference(driver, args.reference)
        if args.acheteur:
            fill_acheteur_public(driver, args.acheteur)

        launch_search(driver)
        marches = fetch_marches_direct(driver)
        for idx, m in enumerate(marches, 1):
            print(f"{idx}. Réf: {m['reference']}")
            print(f"   Objet: {m['objet']}")
            print(f"   Acheteur: {m['acheteur_public']}")
            print(f"   Lieu d'exécution: {m['lieu_execution']}")
            print(f"   Date limite remise: {m['date_limite_remise'].strftime('%d/%m/%Y %H:%M')}")
            print()
        print(f"Total marchés extraits : {len(marches)}")
        input("🔎 Vérifiez la fenêtre, puis appuyez sur Entrée pour fermer…")
    except Exception as e:
        print("Erreur :", e)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
