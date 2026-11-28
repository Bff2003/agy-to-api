from agy import Agy
import sys

# 1. Criar uma instância com as opções padrão da sessão
agy = Agy(
    model="gemini-4-hydrogen-low",
    sandbox=True,
)

# 2. Enviar uma mensagem (modo não interativo)
resposta = agy.print("Explica-me em 2 frases o que faz este projeto.")
print("Resposta:", resposta)

# 3. Continuar a conversa mais recente com outra mensagem
resposta_cont = agy.continue_conversation("E quais são os ficheiros principais?")
print("Continuação:", resposta_cont)

# 4. Pedir resposta em JSON estruturado
resposta_json = agy.print(
    "Lista 3 melhorias possíveis para o projeto.",
    output_format="json",
)
print("JSON:", resposta_json)

# 5. Retomar uma conversa específica pelo ID
# agy.resume("id-da-conversa", prompt="Continua a partir daqui")

# 6. Outros comandos úteis
# print(agy.models())
# print(agy.agents())
