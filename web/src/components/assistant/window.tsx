import { useQuery } from "@tanstack/react-query"
import { useEffect, useId, useRef, useState } from "react"

import { type ICONS, Icon } from "@/components/app/icon"
import { AssistantMark } from "@/components/app/mark"
import { useSmall } from "@/components/app/small"
import { Said } from "@/components/assistant/said"
import { HelpClosed } from "@/components/exam/help-closed"
import { LockNote } from "@/components/locked"
import "@/styles/assistant.css"
import { getAllowance, getTalks } from "@/lib/api"
import {
  askAgain,
  askAssistant,
  assistantWindow,
  closeAssistant,
  hideAssistant,
  openTalk,
  type Standing,
  setSees,
  standing,
  stopTalking,
  useSees,
  useTalk,
  type Window,
} from "@/lib/assistant"
import { shortDay } from "@/lib/dates"
import { examIn } from "@/lib/notices"
import { lockOf } from "@/lib/plan"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

type Face = "talk" | "sees" | "past"

/**
 * The assistant's window (board J98, D270): at the corner of a wide screen or a
 * sheet on a phone, and large over half the page. The page beside it stays in
 * use, so nothing holds the focus in it.
 */
export function AssistantWindow({ large }: Window) {
  const small = useSmall()
  const title = useId()
  const [face, setFace] = useState<Face>("talk")
  const [text, setText] = useState("")
  const field = useRef<HTMLInputElement>(null)
  const thread = useRef<HTMLDivElement>(null)
  const talk = useTalk()
  const here = standing.use()
  const { data: allowance, error } = useQuery({
    queryKey: ["assistant", "allowance"],
    queryFn: getAllowance,
    staleTime: 60_000,
    retry: false,
  })
  const { coming, failed, messages } = talk
  const refused = error ?? failed?.error
  const lock = lockOf(refused)
  const exam = examIn(refused)
  const shut = !!(lockOf(error) || examIn(error))

  // On a phone the keyboard would cover what he opened it for.
  useEffect(() => {
    if (!small) field.current?.focus({ preventScroll: true })
  }, [small])
  // The newest is in sight, unless he went back up to read.
  const length = coming?.text.length ?? 0
  // biome-ignore lint/correctness/useExhaustiveDependencies: whenever something more is said.
  useEffect(() => {
    const { current } = thread
    if (!current) return
    const below =
      current.scrollHeight - current.scrollTop - current.clientHeight
    if (!length || below < 240) current.scrollTop = current.scrollHeight
  }, [messages.length, length, !failed])

  const say = (words: string) => {
    setFace("talk")
    setText("")
    askAssistant(words)
    field.current?.focus({ preventScroll: true })
  }
  const turnTo = (next: Face) => setFace(face === next ? "talk" : next)
  const state = coming ? (coming.text ? "answer" : "think") : "rest"

  return (
    <section
      role="dialog"
      aria-labelledby={title}
      data-assistant-window={large ? "large" : "small"}
      className="as-win"
      onKeyDown={(event) => {
        if (event.key !== "Escape") return
        event.stopPropagation()
        // Inside a full screen Escape would close that too.
        event.preventDefault()
        closeAssistant()
      }}
    >
      <header className="as-head">
        <AssistantMark size={40} state={state} />
        <div className="as-name">
          <h2 id={title}>مساعدك</h2>
          <p role="status">
            {{ rest: "جاهز", think: "يفكّر", answer: "يجيب" }[state]}
          </p>
        </div>
        <HeadKey
          icon="clock"
          name="محادثاتك"
          pressed={face === "past"}
          onPress={() => turnTo("past")}
        />
        <HeadKey
          icon={large ? "shrink" : "expand"}
          name={large ? "صغّر النافذة" : "كبّر النافذة"}
          onPress={() => {
            assistantWindow.set({ ...assistantWindow.get(), large: !large })
          }}
        />
        <HeadKey icon="minus" name="صغّره إلى زر" onPress={closeAssistant} />
        <HeadKey
          icon="close"
          name="أخفِ مساعدك"
          onPress={() => hideAssistant(true)}
        />
      </header>
      <SeesKey
        here={here}
        open={face === "sees"}
        onPress={() => turnTo("sees")}
      />
      <div ref={thread} role="log" aria-label="المحادثة" className="as-thread">
        {face === "sees" ? (
          <WhatItSees here={here} />
        ) : face === "past" ? (
          <Past onOpen={() => setFace("talk")} />
        ) : (
          <>
            {messages.length === 0 && !shut && (
              <Opening here={here} onSay={say} />
            )}
            {messages.map((one) =>
              one.author === "student" ? (
                <p key={one.id} className="as-me">
                  {one.text}
                </p>
              ) : (
                <Said
                  key={one.id}
                  message={one}
                  onAgain={(words) => {
                    setText(words)
                    field.current?.focus()
                  }}
                  asked={questionBefore(messages, one.id)}
                />
              ),
            )}
            {coming && (
              <>
                {coming.text && <Said message={{ ...coming, actions: [] }} />}
                <p className="as-wait">
                  <AssistantMark size={24} state={state} />
                  {coming.text ? "يراجع الجملة التالية" : "يبحث في كتابك"}
                </p>
              </>
            )}
            {lock ? (
              <LockNote lock={lock} />
            ) : exam ? (
              <HelpClosed exam={exam} />
            ) : failed ? (
              <div role="alert" className="as-card">
                <p>
                  {saidBy(failed.error.body) ?? apiErrorMessage(failed.error)}
                </p>
                <button
                  type="button"
                  className="app-key"
                  onClick={() => askAgain()}
                >
                  جرّب مرة ثانية
                </button>
              </div>
            ) : (
              allowance &&
              !allowance.available && (
                <p role="status" data-off className="as-card">
                  {allowance.message}
                </p>
              )
            )}
          </>
        )}
      </div>
      {face === "talk" && !shut && (
        <form
          className="as-field"
          onSubmit={(event) => {
            event.preventDefault()
            if (text.trim() && !coming) say(text.trim())
          }}
        >
          <input
            ref={field}
            type="text"
            aria-label="اسأل مساعدك"
            placeholder="اسأل مساعدك"
            autoComplete="off"
            maxLength={2000}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          {coming ? (
            <button
              type="button"
              aria-label="أوقف الجواب"
              className="as-send"
              onClick={() => stopTalking()}
            >
              <Icon name="stop" size={20} />
            </button>
          ) : (
            text.trim() && (
              <button type="submit" aria-label="أرسل" className="as-send">
                <Icon name="send" size={20} />
              </button>
            )
          )}
        </form>
      )}
    </section>
  )
}

/** The server's own words for the student, where its answer has some. */
function saidBy(body: unknown) {
  const { message } = (body ?? {}) as { message?: unknown }
  return typeof message === "string" ? message : undefined
}

const questionBefore = (messages: { id: string; text: string }[], id: string) =>
  messages[messages.findIndex((one) => one.id === id) - 1]?.text ?? ""

function HeadKey({
  icon,
  name,
  pressed,
  onPress,
}: {
  icon: keyof typeof ICONS
  name: string
  pressed?: boolean
  onPress: () => void
}) {
  return (
    <button
      type="button"
      aria-label={name}
      aria-pressed={pressed}
      title={name}
      className="as-key"
      onClick={onPress}
    >
      <Icon name={icon} size={20} />
    </button>
  )
}

/** «أرى»: where he is, always in sight, and the way to what is sent of it. */
function SeesKey({
  here,
  open,
  onPress,
}: {
  here?: Standing
  open: boolean
  onPress: () => void
}) {
  const sees = useSees()
  const where =
    here &&
    [
      here.book,
      sees.page && `صفحة ${here.number}`,
      sees.page && sees.question && here.activity?.name.replaceAll("$", ""),
    ]
      .filter(Boolean)
      .join("، ")
  return (
    <button
      type="button"
      aria-expanded={open}
      className="as-sees"
      onClick={onPress}
    >
      <Icon name="eye" size={20} />
      <span>
        <small>أرى</small>
        <b>{where ?? "لا أرى مكانك الآن"}</b>
      </span>
      <Icon name={open ? "up" : "down"} />
    </button>
  )
}

function WhatItSees({ here }: { here?: Standing }) {
  const sees = useSees()
  return (
    <>
      <p>هذا كل ما يصله مع سؤالك. أطفئ ما لا تريده.</p>
      <ul className="as-list">
        <li>
          <Icon name="subjects" size={20} />
          <span>
            <b>الكتاب</b>
            <small>
              {here ? `${here.book}، ${here.kind}` : "لا كتاب مفتوح"}
            </small>
          </span>
        </li>
        <Switch
          icon="leaf"
          name="الصفحة"
          what={
            here
              ? [here.number, here.lesson].filter(Boolean).join("، ")
              : "لا صفحة مفتوحة"
          }
          on={sees.page}
          onChange={(page) => setSees({ page })}
        />
        <Switch
          icon="exam"
          name="السؤال"
          what={here?.activity?.name.replaceAll("$", "") ?? "لا سؤال مفتوح"}
          on={sees.page && sees.question}
          // It stands on its page, so it brings that with it.
          onChange={(question) =>
            setSees(question ? { question, page: true } : { question })
          }
        />
        <Switch
          icon="pen"
          name="ما كتبته"
          what="السطور المطبوعة في MathLab. خط يدك لا يصله."
          on={sees.page && sees.question && sees.writing}
          onChange={(writing) =>
            setSees(
              writing ? { writing, question: true, page: true } : { writing },
            )
          }
        />
      </ul>
      <p className="app-t14 app-soft">لا يصله اسمك ولا رقمك.</p>
    </>
  )
}

function Switch({
  icon,
  name,
  what,
  on,
  onChange,
}: {
  icon: keyof typeof ICONS
  name: string
  what: string
  on: boolean
  onChange: (on: boolean) => void
}) {
  return (
    <li className={cn(!on && "as-off")}>
      <Icon name={icon} size={20} />
      <span>
        <b>{name}</b>
        <small>{what}</small>
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={name}
        className="as-switch"
        onClick={() => onChange(!on)}
      />
    </li>
  )
}

/** The first moves, for where he is (board J98). */
function Opening({
  here,
  onSay,
}: {
  here?: Standing
  onSay: (words: string) => void
}) {
  const sees = useSees()
  const activity = sees.page && sees.question ? here?.activity : undefined
  const moves: [keyof typeof ICONS, string][] = !here
    ? []
    : activity
      ? activity.solved
        ? [
            ["leaf", "اشرح لي هذا المثال"],
            ["hint", "أعطني مثالًا أبسط"],
            ["exam", "اسألني عن هذا الدرس"],
          ]
        : [
            ["hint", "أعطني تلميحًا"],
            ["leaf", "اشرح لي فكرة هذا السؤال"],
            ["exam", "اسألني عن هذا الدرس"],
          ]
      : [
          ["leaf", "اشرح لي هذه الصفحة"],
          ["exam", "اسألني عن هذا الدرس"],
        ]
  return (
    <>
      <div className="as-hero">
        <AssistantMark size={84} />
        <h3>وين واقف؟</h3>
        {moves.length > 0 && <p>أقدر أبدأ معك من هنا:</p>}
      </div>
      {moves.map(([icon, words]) => (
        <button
          key={words}
          type="button"
          className="as-move"
          onClick={() => onSay(words)}
        >
          <Icon name={icon} size={20} />
          <b>{words}</b>
          <Icon name="next" />
        </button>
      ))}
    </>
  )
}

/** «محادثاتك»: the last ones, each by the page it was about. */
function Past({ onOpen }: { onOpen: () => void }) {
  const { data: talks, error } = useQuery({
    queryKey: ["assistant", "talks"],
    queryFn: getTalks,
    staleTime: 0,
    retry: false,
  })
  const [failed, setFailed] = useState<unknown>()
  const open = (id?: string) => openTalk(id).then(onOpen, setFailed)
  const wrong = failed ?? error
  return (
    <>
      <button type="button" className="app-key" onClick={() => open()}>
        <Icon name="plus" />
        محادثة جديدة
      </button>
      {wrong ? (
        <p role="alert">
          {saidBy((wrong as { body?: unknown }).body) ?? apiErrorMessage(wrong)}
        </p>
      ) : (
        talks?.length === 0 && <p>لا محادثات بعد.</p>
      )}
      {talks?.map(({ id, page_name, last_message_at }) => (
        <button
          key={id}
          type="button"
          className="as-move"
          onClick={() => open(id)}
        >
          <span>
            <b>{page_name?.lesson_name ?? "محادثة"}</b>
            <small>
              {page_name?.printed_page_number &&
                `صفحة ${page_name.printed_page_number}، `}
              {shortDay(last_message_at)}
            </small>
          </span>
          <Icon name="next" />
        </button>
      ))}
    </>
  )
}
