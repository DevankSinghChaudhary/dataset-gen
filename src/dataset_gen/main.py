from dataset_gen.auth import AuthCodex
from dataset_gen.topic import Topic

authcodex = AuthCodex()
authcodex.authenticate()
topic = Topic()


def main():
    while True:
        topics = topic.generate()

        for _topic in topics:
            pass
