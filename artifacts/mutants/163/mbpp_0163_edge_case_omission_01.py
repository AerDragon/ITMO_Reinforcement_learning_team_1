from math import tan, pi
def area_polygon(s, l):
  if s == 3:
    return 0
  area = s * (l ** 2) / (4 * tan(pi / s))
  return area