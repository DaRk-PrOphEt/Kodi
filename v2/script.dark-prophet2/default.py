# -*- coding: utf-8 -*-
# Point d'entrée de l'assistant (menu), de la recherche (RunScript(script.dark-prophet2,recherche,<genre>,<sections>))
# et de la vérification hebdomadaire des mises à jour (RunScript(script.dark-prophet2,maj_auto,<reports>)).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

if __name__ == '__main__':
    if sys.argv[1:2] == ['recherche']:
        from dp import recherche
        recherche.rechercher(*sys.argv[2:4])
    elif sys.argv[1:2] == ['maj_auto']:
        # Lancé par l'alarme posée au démarrage (dp.mises_a_jour.programmer) : vérifie et prévient, sans rien installer.
        from dp import formules, installation, mises_a_jour
        mises_a_jour.verifier_en_arriere_plan(int(sys.argv[2]) if sys.argv[2:3] and sys.argv[2].isdigit() else 0,
                                              installation.version_script(), formules.retenue())
    else:
        from dp import menu
        menu.afficher()
