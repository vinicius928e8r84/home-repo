V1 = """# Roteiro inventado

Um texto de abertura que a página ignora.

## Kitchen (Cozinha) · 2 min

### The kettle (A chaleira)

*Veio de: caderno, página 3.*

**Tela**

Uma chaleira no fogão, com zoom em **vapor**.

**Fala**

- Look at this kettle.
  *Olha essa chaleira.*
- It whistles when the water is ready.
  *Ela apita quando a água fica pronta.*
- I never burn my tea anymore.
  *Eu nunca mais queimo meu chá.*

### The timer (O relógio)

**Fala**

- Set `[minutes]` minutes on the timer.
  *Coloca [minutos] minutos no relógio.*

**Fazer**

Girar o botão até `[minutes]`.

**Ponte**

- Now we move to the garden.
  *Agora a gente vai pro jardim.*

## Garden (Jardim) · 1 min

### The hose (A mangueira)

**Fala**

- The hose leaks at night.
  *A mangueira vaza de noite.*

**Pedido ao agente**

> Fix the hose, please.
"""
V2 = V1.replace("- It whistles when the water is ready.\n  *Ela apita quando a água fica pronta.*",
                "- You hear it from the other room.\n  *Você ouve do outro quarto.*")
