# -*- coding: utf-8 -*-
# Point d'entrée de l'assistant (menu), des tuiles des rangées (source « plugin » : recherche et vStream), de la recherche
# et de vStream du menu latéral 2.0.1 (RunScript(script.dark-prophet2,recherche,<genre>,<sections>), RunScript(…,vstream[,chercher]))
# et de la vérification des mises à jour : hebdomadaire (RunScript(script.dark-prophet2,maj_auto,<reports>)) ou lancée
# par l'assistant qui s'ouvre (maj_ouverture).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

if __name__ == '__main__':
    if sys.argv[0].startswith('plugin://'):
        # Tuile d'une rangée (plugin://script.dark-prophet2/?action=recherche&genre=…&sections=… ou ?action=vstream) ;
        # sans action : l'assistant, ouvert par Kodi (liste des extensions, RunAddon) comme une source « plugin ».
        from dp import recherche
        if not recherche.tuile(int(sys.argv[1]), sys.argv[2]):
            from dp import menu
            menu.afficher()
    elif sys.argv[1:2] == ['recherche']:
        from dp import recherche
        recherche.rechercher(*sys.argv[2:4])
    elif sys.argv[1:2] == ['vstream']:
        from dp import recherche
        recherche.vstream(*sys.argv[2:3])
    elif sys.argv[1:2] == ['maj_ouverture']:
        # Lancé par l'assistant qui s'ouvre, en parallèle : le menu n'attend pas le réseau.
        from dp import formules, installation, mises_a_jour
        mises_a_jour.verifier_en_arriere_plan(0, installation.version_script(), formules.retenue(), ouverture=True)
    elif sys.argv[1:2] == ['maj_auto']:
        # Lancé par l'alarme posée au démarrage (dp.mises_a_jour.programmer) : vérifie et prévient, sans rien installer.
        from dp import formules, installation, mises_a_jour
        mises_a_jour.verifier_en_arriere_plan(int(sys.argv[2]) if sys.argv[2:3] and sys.argv[2].isdigit() else 0,
                                              installation.version_script(), formules.retenue())
    else:
        from dp import menu
        menu.afficher()
