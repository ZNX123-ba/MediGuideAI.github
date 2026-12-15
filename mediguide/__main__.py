import argparse

from .agent import Agent



def main():
    parser = argparse.ArgumentParser(description="MediGuide AI fictional hospital navigation harness")
    parser.add_argument("--offline", action="store_true", help="Use the local interpreter only")
    parser.add_argument("--outside-hospital", action="store_true")
    args = parser.parse_args()
    agent = Agent(course_only=True, in_hospital=not args.outside_hospital)
    print("MediGuide AI | Fictional cases only. Type /reset or /quit.")
    while True:
        try:
            text = input("Patient: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text == "/quit":
            break
        if text == "/reset":
            agent = Agent(course_only=True, in_hospital=not args.outside_hospital)
            continue
        print(agent.run(text, web=True), end="\n\n")


if __name__ == "__main__":
    main()
