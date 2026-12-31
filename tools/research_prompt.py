"""Separate local Windows operator decision. No browser, network or key access."""
import json
import sys


def summary(info):
    return (
        f"Order {info['prefix']}   ·   {info['city']}   ·   {info['persona']}\n"
        f"{info['target']} requested   ·   {info['language']}   ·   {info['minutes']} minutes\n"
        f"Estimate {info['estimated']} credits for {len(info['queries'])} searches and {2*info['target']} evidence checks. Actual use can vary.\n"
        f"Provider balance {info['balance']}   ·   authorize up to {info['available']} after receipts and key limits\n"
        "Stop at the requested new employers with verified local sites or the time limit.\n"
        f"Local staff {info['minimum']} to {info['maximum'] or 'open'}\n"
        +", ".join(info["area"])+"\n"+", ".join(info["sectors"])+"\n\n"
        +"\n".join(info["queries"])
        +"\n\nProceed only with spending permission, pay-as-you-go and automatic top-ups OFF."
    )


def main():
    import tkinter as tk
    from tkinter import ttk
    info=json.load(sys.stdin)
    phrase="APPROVE "+info["prefix"]
    root=tk.Tk()
    root.title("Growth OS   ·   Independent operator review")
    root.attributes("-topmost", True)
    frame=ttk.Frame(root,padding=18)
    frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Review live Tavily research",font=("Segoe UI",15,"bold")).pack(anchor="w")
    details=tk.Text(frame,height=15,width=76,wrap="word",padx=8,pady=8,font=("Segoe UI",10))
    scroll=ttk.Scrollbar(details,command=details.yview)
    scroll.pack(side="right",fill="y")
    details.configure(yscrollcommand=scroll.set)
    details.insert("1.0",summary(info))
    details.configure(state="disabled")
    details.pack(fill="both",expand=True,pady=10)
    checked=tk.BooleanVar()
    ttk.Checkbutton(frame,text="I have spending permission. Pay-as-you-go and automatic top-ups are off.",
                    variable=checked).pack(anchor="w")
    ttk.Label(frame,text="Type "+phrase+" to seal this order. Final approval stays in Growth OS.").pack(anchor="w",pady=8)
    entry=ttk.Entry(frame)
    entry.pack(fill="x")
    def approve():
        if checked.get() and entry.get().strip()==phrase:
            sys.stdout.write("approved")
            root.destroy()
        else:root.bell()
    ttk.Button(frame,text="Decline",command=root.destroy).pack(side="left",pady=12)
    ttk.Button(frame,text="Seal this order",command=approve).pack(side="right",pady=12)
    root.after(180000,root.destroy)
    root.mainloop()


if __name__=="__main__":main()
