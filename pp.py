# -- coding: utf-8 --
import argparse
import time
import unicodedata
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import os

# --- NOUVELLE FONCTION POUR GÉRER L'OVERLAY ---
def handle_popups(driver):
    """
    Check and close any known pop-ups or overlays that might intercept clicks.
    """
    wait = WebDriverWait(driver, 10)
    try:
        # Check for the advice popup blocking the click, based on your error log
        print("🔎 Recherche de pop-up ou d'overlay...")
        
        # Look for a close button within the blocking element
        # Based on the HTML structure, it's often a button or link with a specific class or text
        try:
            close_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "#contentFicheConseil .close-button"))
            )
            close_button.click()
            print("✅ Pop-up fermé.")
        except TimeoutException:
            print("❌ Pas de pop-up à fermer ou bouton de fermeture non trouvé.")
        
        # You might also have a general overlay div to close
        try:
            overlay = driver.find_element(By.CSS_SELECTOR, ".modal-backdrop")
            if overlay.is_displayed():
                driver.execute_script("arguments[0].style.display = 'none';", overlay)
                print("✅ Overlay caché.")
        except (NoSuchElementException, ElementClickInterceptedException):
            pass

    except Exception as e:
        print(f"⚠ Erreur lors de la gestion des pop-ups: {e}")

# Ensure the 'uploads' folder exists for future document downloads
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

SEARCH_URL = (
    "https://www.marchespublics.gov.ma/"
    "index.php?page=entreprise.EntrepriseAdvancedSearch"
    "&searchAnnCons="
)

def normalize_text(text: str) -> str:
    """
    Normalize a string by removing accents and converting to lowercase.
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def select_domain(driver, domain: str):
    """
    Open the domain selection popup and select the matching domain.
    """
    if not domain:
        return

    wait = WebDriverWait(driver, 15)
    print(f"🔍 Sélection du domaine d'activité: '{domain}'")

    # --- ÉTAPE AJOUTÉE : Gérer les pop-ups avant de cliquer ---
    handle_popups(driver)

    # Open the domain selection popup
    try:
        wait.until(EC.element_to_be_clickable(
            (By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_domaineActivite_linkDisplay")
        )).click()
    except ElementClickInterceptedException:
        # Si la première tentative échoue, utiliser JavaScript pour forcer le clic
        print("⚠ Clic intercepté, tentative de clic via JavaScript...")
        element = driver.find_element(By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_domaineActivite_linkDisplay")
        driver.execute_script("arguments[0].click();", element)

    main_handle = driver.current_window_handle

    # Wait for the popup window to open
    WebDriverWait(driver, 10).until(lambda d: len(d.window_handles) > 1)
    popup_handle = [h for h in driver.window_handles if h != main_handle][0]

    driver.switch_to.window(popup_handle)

    # Expand all domain trees to make labels visible
    driver.execute_script("""
        document.querySelectorAll('ul.indent-ss-cat, ul.indent-cat').forEach(u => u.style.display='block');
        document.querySelectorAll('img[id^="sous-cats_img_plus_moins_"]').forEach(i => {
            if (i.src.indexOf('picto-plus.gif') !== -1) {
                i.src = i.src.replace('picto-plus.gif','picto-moins.gif');
            }
        });
    """)
    time.sleep(0.3)  # Allow DOM update

    # Normalize input domain tokens
    norm_input = normalize_text(domain)
    tokens = [t for t in norm_input.replace(",", " ").split() if t]

    # Search label containing all tokens (order-independent)
    labels = driver.find_elements(By.TAG_NAME, "label")
    target_label = None
    for lbl in labels:
        try:
            norm_lbl = normalize_text(lbl.text or "")
            if all(tok in norm_lbl for tok in tokens):
                target_label = lbl
                break
        except Exception:
            continue

    # Fallback: search by substring match (case insensitive)
    if not target_label:
        try:
            xpath_query = (f"//label[contains(translate(normalize-space(.), "
                           "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{norm_input}')]")
            target_label = driver.find_element(By.XPATH, xpath_query)
        except Exception:
            target_label = None

    if not target_label:
        print(f"⚠ Domaine '{domain}' introuvable dans la popup. Ignoré.")
        driver.switch_to.window(main_handle)
        return

    # Check associated checkbox (preceding input of type checkbox)
    try:
        checkbox = target_label.find_element(By.XPATH, "./preceding::input[@type='checkbox'][1]")
        if not checkbox.is_selected():
            checkbox.click()
    except Exception as e:
        print(f"⚠ impossible de cocher la checkbox du domaine: {e}")

    # Validate selection by clicking the validate button
    try:
        WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.ID, "ctl0_CONTENU_PAGE_validateButton"))
        ).click()
    except Exception as e:
        print(f"⚠ Échec clic sur Valider dans la popup domaine: {e}")

    # Wait for the popup to close and switch back
    WebDriverWait(driver, 5).until(lambda d: len(d.window_handles) == 1)
    driver.switch_to.window(main_handle)
    time.sleep(0.5)


def fill_acheteur_public(driver, acheteur: str):
    """
    Fill the 'Acheteur public' autocomplete field.
    """
    if not acheteur:
        return

    wait = WebDriverWait(driver, 10)
    print(f"🔍 Remplissage acheteur public: '{acheteur}'")
    inp = wait.until(EC.visibility_of_element_located((By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_orgName")))
    inp.clear()
    inp.send_keys(acheteur)
    time.sleep(0.5)  # Allow autocomplete to load
    inp.send_keys(Keys.TAB)
    time.sleep(0.2)


def fill_reference(driver, reference: str):
    """
    Fill the 'Référence' input field.
    """
    if not reference:
        return

    wait = WebDriverWait(driver, 10)
    print(f"🔍 Remplissage référence: '{reference}'")

    try:
        ref_input = wait.until(EC.visibility_of_element_located((By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_reference")))
    except Exception as e:
        print(f"⚠ champ Référence introuvable: {e}")
        return

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", ref_input)
    except Exception:
        pass

    try:
        ref_input.clear()
    except Exception:
        pass

    try:
        ref_input.send_keys(reference)
        driver.execute_script(
            "arguments[0].dispatchEvent(new Event('input')); arguments[0].blur();",
            ref_input,
        )
        time.sleep(0.2)
    except Exception:
        try:
            driver.execute_script(
                "arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('input'));",
                ref_input,
                reference,
            )
            driver.execute_script("arguments[0].blur();", ref_input)
            time.sleep(0.2)
        except Exception as e2:
            print(f"⚠ impossible de forcer la référence par JS: {e2}")


def launch_search(driver):
    """
    Click the search button to launch the search.
    """
    print("🔎 Lancement de la recherche")
    WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.ID, "ctl0_CONTENU_PAGE_AdvancedSearch_lancerRecherche"))
    ).click()
    
    wait = WebDriverWait(driver, 30)
    try:
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table.table-results")))
        print("✅ Résultats de la recherche chargés.")
    except TimeoutException:
        print("⚠ Le chargement des résultats a pris trop de temps. La page est peut-être vide ou un problème est survenu.")


def set_page_size(driver, size: int):
    """
    Selects the number of results to display per page.
    """
    wait = WebDriverWait(driver, 10)
    print(f"⚙ Tentative de changer la taille de la page à {size} résultats...")

    try:
        select_element = wait.until(
            EC.presence_of_element_located((By.ID, "ctl0_CONTENU_PAGE_resultSearch_listePageSizeTop"))
        )
        select = Select(select_element)
        select.select_by_value(str(size))
        print(f"✅ Taille de la page changée à {size}.")
        time.sleep(2)  # Wait for the page to refresh with new results
    except Exception as e:
        print(f"⚠ Impossible de changer la taille de la page : {e}")


def fetch_marches_direct(driver, timeout=30):
    """
    Fetch and parse the search results into a list of dictionaries.
    """
    wait = WebDriverWait(driver, timeout)

    try:
        wait.until(EC.presence_of_element_located((
            By.CSS_SELECTOR,
            "table.table-results tbody tr:not(.dataTables_empty)"
        )))
    except TimeoutException:
        print("⚠ Aucun marché trouvé ou délai dépassé lors de l’attente des résultats.")
        return []

    marches = []
    rows = driver.find_elements(By.CSS_SELECTOR, "table.table-results tbody tr:not(.dataTables_empty)")
    for tr in rows:
        try:
            reference = tr.find_element(By.CSS_SELECTOR, "span.ref").text.strip()
            objet = tr.find_element(By.CSS_SELECTOR, "div[id$='_panelBlocObjet']").text.replace("Objet : ", "").strip().replace("\n", " ")
            acheteur = tr.find_element(By.CSS_SELECTOR, "div[id$='_panelBlocDenomination']").text.replace("Acheteur public : ", "").strip().replace("\n", " ")
            raw_lieu = tr.find_element(By.CSS_SELECTOR, "div[id$='_panelBlocLieuxExec']").text.strip()
            lieu_execution = raw_lieu.splitlines()[0].strip()
            raw_dt = tr.find_element(By.CSS_SELECTOR, "td[headers='cons_dateEnd'] .cloture-line").text.strip()
            date_str, time_str = raw_dt.split()
            date_limite_remise = datetime.strptime(f"{date_str} {time_str}", "%d/%m/%Y %H:%M")

            try:
                link_element = tr.find_element(By.CSS_SELECTOR, "div[id$='_panelAction'] > a:first-child")
                link_href = link_element.get_attribute('href')
            except Exception as e:
                print(f"⚠ Échec de la récupération du lien pour une ligne : {e}")
                link_href = None

            marches.append({
                "reference": reference,
                "objet": objet,
                "acheteur_public": acheteur,
                "lieu_execution": lieu_execution,
                "date_limite_remise": date_limite_remise,
                "link": link_href,
            })
        except Exception as e:
            print(f"⚠ Échec parsing d’une ligne de résultat : {e}")
            continue

    return marches


def init_driver(headless=False):
    """
    Initialize Chrome WebDriver with given options.
    """
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-blink-features=AutomationControlled")

    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=opts)


def run_scraper(domaine="", acheteur="", reference="", headless=True):
    """
    Main function to run the scraping process with filters.
    Returns a list of dictionaries with scraped data.
    """
    print("🚀 Début du scraping...")
    driver = init_driver(headless=headless)
    scraped_data = []
    
    try:
        driver.get(SEARCH_URL)

        if domaine:
            select_domain(driver, domaine)
        if reference:
            fill_reference(driver, reference)
        if acheteur:
            fill_acheteur_public(driver, acheteur)

        launch_search(driver)
        
        # We need to adapt the scraper to return the fields expected by the backend
        set_page_size(driver, 500)
        
        raw_marches = fetch_marches_direct(driver)
        
        for marche in raw_marches:
            # We must map the new scraped data fields to the fields in the Tender model
            scraped_data.append({
                "title": marche['objet'],
                "description": marche['objet'], # Using objet as a simple description
                "amount": None, # The scraper doesn't get the amount
                "currency": None, # The scraper doesn't get the currency
                "publication_date": None, # The scraper doesn't get publication_date
                "deadline_date": marche['date_limite_remise'],
                "sector": domaine, # We can use the searched domain as the sector
                "status": "En cours", # Default status
                "source_url": marche['link'],
                "reference": marche['reference'],
                "acheteur": marche['acheteur_public'],
                "documents": [] # This scraper doesn't download documents directly
            })
            
    except Exception as e:
        print(f"❌ Une erreur est survenue pendant le scraping : {e}")
    finally:
        driver.quit()
        print("✅ Fin du scraping.")
        
    return scraped_data

if __name__ == "__main__":
    # You can test the scraper directly with command line arguments
    parser = argparse.ArgumentParser(
        description="Recherche de marchés publics avec filtres domaine, acheteur, référence"
    )
    parser.add_argument("--domaine", default="", help="Domaine d'activité")
    parser.add_argument("--acheteur", default="", help="Acheteur public")
    parser.add_argument("--reference", default="", help="Référence du marché")
    parser.add_argument("--headless", action="store_true", help="Mode headless")
    args = parser.parse_args()

    results = run_scraper(
        domaine=args.domaine,
        acheteur=args.acheteur,
        reference=args.reference,
        headless=args.headless
    )
    
    for idx, m in enumerate(results, 1):
        print(f"{idx}. Titre: {m['title']}")
        print(f"   Référence: {m['reference']}")
        print(f"   Acheteur: {m['acheteur']}")
        print(f"   Date limite: {m['deadline_date'].strftime('%d/%m/%Y %H:%M')}")
        print(f"   URL: {m['source_url']}\n")

    print(f"Total marchés extraits : {len(results)}")