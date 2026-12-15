import * as React from "react"

const Button = React.forwardRef<
  HTMLButtonElement,
  React.ButtonHTMLAttributes<HTMLButtonElement>
>(({ className = "", ...props }, ref) => (
  <button
    className={`inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-transparent px-4 py-2.5 font-medium text-sm transition-colors
      ${props.disabled ? 'opacity-50 cursor-not-allowed' : 'hover:brightness-110'}
      ${className}`}
    ref={ref}
    {...props}
  />
))
Button.displayName = "Button"

export { Button }
