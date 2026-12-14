import { useEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { Button } from "../../components/Button";
import { SendIcon } from "../../components/icons";
import styles from "./Composer.module.css";

type Props = {
  value: string;
  onChange: (v: string) => void;
  onSend: (v: string) => void;
  disabled: boolean;
};

export function Composer({ value, onChange, onSend, disabled }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);

  // Grow with the text, up to about 6 lines.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (!disabled && value.trim()) onSend(value);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <form className={styles.composer} onSubmit={submit}>
      <div className={styles.box}>
        <textarea
          ref={ref}
          id="chat-message"
          aria-label="Message"
          className={styles.input}
          rows={1}
          placeholder="Describe your issue, with your email and the last 4 digits of your phone"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
        />
        <Button type="submit" size="icon" aria-label="Send" disabled={disabled || !value.trim()}>
          <SendIcon />
        </Button>
      </div>
      <p className={styles.hint}>Enter to send · Shift + Enter for a new line · all data is synthetic</p>
    </form>
  );
}
