from app import create_app

if __name__ == "__main__":
    # use_reloader=False: the reloader would start the scheduler twice
    create_app().run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
