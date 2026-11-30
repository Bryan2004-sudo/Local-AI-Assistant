if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    from jarvis_local.ui.window import main

    main()
