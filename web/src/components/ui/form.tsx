import type * as LabelPrimitive from "@radix-ui/react-label"
import { Slot } from "@radix-ui/react-slot"
import * as React from "react"
import {
  Controller,
  type ControllerProps,
  type FieldPath,
  type FieldValues,
  FormProvider,
  useFormContext,
  useFormState,
} from "react-hook-form"

import { Label } from "@/components/ui/label"
import { cn } from "@/lib/utils"

const Form = FormProvider

const FormFieldContext = React.createContext<{ name: string; id: string }>({
  name: "",
  id: "",
})

function FormField<
  TFieldValues extends FieldValues = FieldValues,
  TName extends FieldPath<TFieldValues> = FieldPath<TFieldValues>,
>(props: ControllerProps<TFieldValues, TName>) {
  const id = React.useId()
  return (
    <FormFieldContext.Provider value={{ name: props.name, id }}>
      <Controller {...props} />
    </FormFieldContext.Provider>
  )
}

function useFormField() {
  const { name, id } = React.useContext(FormFieldContext)
  const { getFieldState } = useFormContext()
  const formState = useFormState({ name })
  return {
    error: getFieldState(name, formState).error,
    inputId: `${id}-input`,
    hintId: `${id}-hint`,
    messageId: `${id}-message`,
  }
}

function FormItem({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("flex flex-col gap-1.5", className)} {...props} />
}

function FormLabel(props: React.ComponentProps<typeof LabelPrimitive.Root>) {
  const { inputId } = useFormField()
  return <Label htmlFor={inputId} {...props} />
}

/** Ties the input to its label, its hint and its error message. */
function FormControl({
  hasHint = false,
  ...props
}: React.ComponentProps<typeof Slot> & { hasHint?: boolean }) {
  const { error, inputId, hintId, messageId } = useFormField()
  const describedBy = error ? messageId : hasHint ? hintId : undefined
  return (
    <Slot
      id={inputId}
      aria-describedby={describedBy}
      aria-invalid={error ? true : undefined}
      {...props}
    />
  )
}

/** Gives way to the error message, which already says what to do. */
function FormHint({ className, ...props }: React.ComponentProps<"p">) {
  const { error, hintId } = useFormField()
  if (error) return null
  return (
    <p
      id={hintId}
      className={cn("text-meta text-ink-secondary", className)}
      {...props}
    />
  )
}

/** Always in the page, so screen readers announce text that appears in it. */
function FormMessage() {
  const { error, messageId } = useFormField()
  return (
    <p
      id={messageId}
      aria-live="polite"
      className="text-meta text-wrong empty:-mt-1.5"
    >
      {error?.message}
    </p>
  )
}

export {
  Form,
  FormControl,
  FormField,
  FormHint,
  FormItem,
  FormLabel,
  FormMessage,
}
