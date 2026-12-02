# -*- coding: utf-8 -*-
# Point d'entrée de l'assistant (menu) et de la recherche : RunScript(script.dark-prophet2[,recherche,<genre>,<sections>]).
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

if __name__ == '__main__':
    if sys.argv[1:2] == ['recherche']:
        from dp import recherche
        recherche.rechercher(*sys.argv[2:4])
    else:
        from dp import menu
        menu.afficher()
